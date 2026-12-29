"""The volunteer schedule: see shifts, find who's free, fill and empty a shift."""
from flask import Blueprint, jsonify, request

from ..database import get_db
from ..helpers import ApiError, int_arg, json_body, today

bp = Blueprint("shifts", __name__, url_prefix="/api/shifts")


def _get_shift(db, shift_id):
    shift = db.execute(
        "SELECT sh.*, s.campus_id FROM shifts sh JOIN services s ON s.id = sh.service_id"
        " WHERE sh.id = ?", (shift_id,)).fetchone()
    if not shift:
        raise ApiError("Shift not found", 404)
    return shift


@bp.get("")
def list_shifts():
    clauses, params = ["s.service_date >= ?"], [today().isoformat()]
    campus_id = int_arg("campus_id")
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


@bp.get("/<int:shift_id>/candidates")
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


@bp.post("/<int:shift_id>/assign")
def assign_shift(shift_id):
    db = get_db()
    shift = _get_shift(db, shift_id)
    try:
        vid = int(json_body().get("volunteer_id"))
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


@bp.post("/<int:shift_id>/unassign")
def unassign_shift(shift_id):
    db = get_db()
    _get_shift(db, shift_id)
    db.execute("UPDATE shifts SET volunteer_id = NULL WHERE id = ?", (shift_id,))
    db.commit()
    return jsonify(ok=True)
