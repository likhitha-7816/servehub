"""ServeHub: volunteer scheduling and attendance dashboard for a multi-campus church."""
import csv
import io 
import os
import re
import sqlite3
from datetime import date

from flask import Flask, Response, current_app, jsonify, render_template, request

from . import db as dbmod
from .db import get_db

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def _today():
    return current_app.config.get("TODAY") or date.today()


def _int_arg(name):
    raw = request.args.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(raw)
    except ValueError:
        raise ApiError(f"'{name}' must be a number")


def _json():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Request body must be a JSON object")
    return data


def create_app(test_config=None):
    app = Flask(__name__)
    app.config["DATABASE"] = os.path.join(app.instance_path, "servehub.sqlite3")
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.instance_path, exist_ok=True)

    app.teardown_appcontext(dbmod.close_db)
    with app.app_context():
        dbmod.init_db(today=app.config.get("TODAY"))

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        return jsonify(error=err.message), err.status

    # Each extra module lives in its own file and plugs in here.
    from .matcher import bp as matcher_bp
    app.register_blueprint(matcher_bp)

    from . import checklist
    app.register_blueprint(checklist.bp)
    with app.app_context():
        checklist.init_tables(get_db(), _today())

    from . import status
    app.register_blueprint(status.bp)
    with app.app_context():
        status.init_tables(get_db(), _today())

    @app.get("/")
    def index():
        return render_template("index.html")

    # ---------- lookups ----------
    @app.get("/api/campuses")
    def campuses():
        rows = get_db().execute("SELECT id, name, city FROM campuses ORDER BY name")
        return jsonify([dict(r) for r in rows])

    @app.get("/api/teams")
    def teams():
        rows = get_db().execute("SELECT id, name FROM teams ORDER BY name")
        return jsonify([dict(r) for r in rows])

    # ---------- dashboard ----------
    @app.get("/api/dashboard")
    def dashboard():
        db = get_db()
        campus_id = _int_arg("campus_id")
        where, params = ("WHERE campus_id = ?", [campus_id]) if campus_id else ("", [])

        trend = [dict(r) for r in db.execute(
            f"""SELECT service_date, SUM(adults) adults, SUM(kids) kids, SUM(online) online
                FROM attendance {where} GROUP BY service_date ORDER BY service_date""", params)]
        for t in trend:
            t["in_person"] = t["adults"] + t["kids"]

        latest = trend[-1] if trend else None
        prior = trend[-2] if len(trend) > 1 else None
        change = None
        if latest and prior and prior["in_person"]:
            change = round((latest["in_person"] - prior["in_person"]) / prior["in_person"] * 100, 1)

        shift_where = "WHERE s.service_date >= ?" + (" AND s.campus_id = ?" if campus_id else "")
        shift_params = [_today().isoformat()] + ([campus_id] if campus_id else [])
        by_team = [dict(r) for r in db.execute(
            f"""SELECT t.name team, COUNT(*) total, COUNT(sh.volunteer_id) filled
                FROM shifts sh JOIN services s ON s.id = sh.service_id
                JOIN teams t ON t.id = sh.team_id {shift_where}
                GROUP BY t.name ORDER BY t.name""", shift_params)]
        total = sum(r["total"] for r in by_team)
        filled = sum(r["filled"] for r in by_team)

        active = db.execute(
            f"SELECT COUNT(*) FROM volunteers WHERE active = 1 {'AND campus_id = ?' if campus_id else ''}",
            params).fetchone()[0]

        return jsonify(
            latest=latest,
            change_pct=change,
            trend=trend,
            active_volunteers=active,
            open_shifts=total - filled,
            fill_rate=round(filled / total * 100, 1) if total else None,
            fill_by_team=by_team,
        )

    # ---------- volunteers ----------
    @app.get("/api/volunteers")
    def list_volunteers():
        clauses, params = [], []
        for col in ("campus_id", "team_id"):
            val = _int_arg(col)
            if val:
                clauses.append(f"v.{col} = ?")
                params.append(val)
        q = (request.args.get("q") or "").strip()
        if q:
            clauses.append("(v.first_name || ' ' || v.last_name LIKE ? OR v.email LIKE ?)")
            params += [f"%{q}%", f"%{q}%"]
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        rows = get_db().execute(
            f"""SELECT v.id, v.first_name, v.last_name, v.email, v.active,
                       v.campus_id, c.name campus, v.team_id, t.name team
                FROM volunteers v JOIN campuses c ON c.id = v.campus_id
                JOIN teams t ON t.id = v.team_id {where}
                ORDER BY v.last_name, v.first_name""", params)
        return jsonify([dict(r) for r in rows])

    @app.post("/api/volunteers")
    def create_volunteer():
        data = _json()
        first = str(data.get("first_name", "")).strip()
        last = str(data.get("last_name", "")).strip()
        email = str(data.get("email", "")).strip().lower()
        if not first or not last:
            raise ApiError("First and last name are required")
        if not EMAIL_RE.match(email):
            raise ApiError("A valid email is required")
        db = get_db()
        try:
            cur = db.execute(
                "INSERT INTO volunteers (first_name, last_name, email, campus_id, team_id)"
                " VALUES (?, ?, ?, ?, ?)",
                (first, last, email, int(data.get("campus_id") or 0), int(data.get("team_id") or 0)))
            db.commit()
        except (ValueError, TypeError):
            raise ApiError("Campus and team must be numbers")
        except sqlite3.IntegrityError as e:
            if "UNIQUE" in str(e):
                raise ApiError("A volunteer with that email already exists", 409)
            raise ApiError("Choose a valid campus and team")
        return jsonify(id=cur.lastrowid), 201

    # ---------- schedule ----------
    @app.get("/api/shifts")
    def list_shifts():
        clauses, params = ["s.service_date >= ?"], [_today().isoformat()]
        campus_id = _int_arg("campus_id")
        if campus_id:
            clauses.append("s.campus_id = ?")
            params.append(campus_id)
        status = request.args.get("status")
        if status == "open":
            clauses.append("sh.volunteer_id IS NULL")
        elif status == "filled":
            clauses.append("sh.volunteer_id IS NOT NULL")
        rows = get_db().execute(
            f"""SELECT sh.id, sh.role, sh.team_id, t.name team, s.service_date, s.start_time,
                       s.campus_id, c.name campus, sh.volunteer_id,
                       v.first_name || ' ' || v.last_name volunteer
                FROM shifts sh JOIN services s ON s.id = sh.service_id
                JOIN campuses c ON c.id = s.campus_id JOIN teams t ON t.id = sh.team_id
                LEFT JOIN volunteers v ON v.id = sh.volunteer_id
                WHERE {' AND '.join(clauses)}
                ORDER BY s.service_date, s.start_time, c.name, t.name, sh.role""", params)
        return jsonify([dict(r) for r in rows])

    def _get_shift(db, shift_id):
        shift = db.execute(
            "SELECT sh.*, s.campus_id FROM shifts sh JOIN services s ON s.id = sh.service_id"
            " WHERE sh.id = ?", (shift_id,)).fetchone()
        if not shift:
            raise ApiError("Shift not found", 404)
        return shift

    @app.get("/api/shifts/<int:shift_id>/candidates")
    def shift_candidates(shift_id):
        """Active volunteers on the same campus and team who are free for that service."""
        db = get_db()
        shift = _get_shift(db, shift_id)
        rows = db.execute(
            """SELECT id, first_name || ' ' || last_name name FROM volunteers
               WHERE active = 1 AND campus_id = ? AND team_id = ?
                 AND id NOT IN (SELECT volunteer_id FROM shifts
                                WHERE service_id = ? AND volunteer_id IS NOT NULL)
               ORDER BY last_name, first_name""",
            (shift["campus_id"], shift["team_id"], shift["service_id"]))
        return jsonify([dict(r) for r in rows])

    @app.post("/api/shifts/<int:shift_id>/assign")
    def assign_shift(shift_id):
        db = get_db()
        shift = _get_shift(db, shift_id)
        try:
            vid = int(_json().get("volunteer_id"))
        except (TypeError, ValueError):
            raise ApiError("volunteer_id is required")
        if shift["volunteer_id"]:
            raise ApiError("This shift is already filled", 409)
        vol = db.execute("SELECT * FROM volunteers WHERE id = ?", (vid,)).fetchone()
        if not vol or not vol["active"]:
            raise ApiError("Volunteer not found or inactive", 404)
        if vol["campus_id"] != shift["campus_id"] or vol["team_id"] != shift["team_id"]:
            raise ApiError("Volunteer must be on this shift's campus and team")
        clash = db.execute(
            "SELECT 1 FROM shifts WHERE service_id = ? AND volunteer_id = ?",
            (shift["service_id"], vid)).fetchone()
        if clash:
            raise ApiError("Volunteer is already serving in this service", 409)
        db.execute("UPDATE shifts SET volunteer_id = ? WHERE id = ?", (vid, shift_id))
        db.commit()
        return jsonify(ok=True)

    @app.post("/api/shifts/<int:shift_id>/unassign")
    def unassign_shift(shift_id):
        db = get_db()
        _get_shift(db, shift_id)
        db.execute("UPDATE shifts SET volunteer_id = NULL WHERE id = ?", (shift_id,))
        db.commit()
        return jsonify(ok=True)

    # ---------- attendance ----------
    @app.post("/api/attendance")
    def record_attendance():
        data = _json()
        try:
            campus_id = int(data.get("campus_id"))
            service_date = date.fromisoformat(str(data.get("service_date")))
            counts = {k: int(data.get(k)) for k in ("adults", "kids", "online")}
        except (TypeError, ValueError):
            raise ApiError("Campus, date (YYYY-MM-DD) and whole-number counts are required")
        if any(v < 0 for v in counts.values()):
            raise ApiError("Counts cannot be negative")
        if service_date > _today():
            raise ApiError("Attendance cannot be recorded for a future date")
        db = get_db()
        if not db.execute("SELECT 1 FROM campuses WHERE id = ?", (campus_id,)).fetchone():
            raise ApiError("Campus not found", 404)
        db.execute(
            """INSERT INTO attendance (campus_id, service_date, adults, kids, online)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (campus_id, service_date)
               DO UPDATE SET adults = excluded.adults, kids = excluded.kids, online = excluded.online""",
            (campus_id, service_date.isoformat(), counts["adults"], counts["kids"], counts["online"]))
        db.commit()
        return jsonify(ok=True), 201
    @app.get("/api/attendance.csv")
    def attendance_csv():
        rows = get_db().execute(
            """SELECT a.service_date, c.name AS campus, a.adults, a.kids, a.online
               FROM attendance a JOIN campuses c ON c.id = a.campus_id
               ORDER BY a.service_date DESC, c.name""").fetchall()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Date", "Campus", "Adults", "Kids", "Online"])
        for r in rows:
            writer.writerow([r["service_date"], r["campus"], r["adults"], r["kids"], r["online"]])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=attendance.csv"})

    return app


if __name__ == "__main__":
    create_app().run(debug=True)
