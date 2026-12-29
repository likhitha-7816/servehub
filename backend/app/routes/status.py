"""Module 3: Campus Weather & Closure Status ("Campus Status").

Staff set each campus to Open, Delayed, Closed or Online only for a Sunday,
with a message for the public. Every change is kept as history. Live severe
weather alerts for each campus come from services/weather_service.py.
"""
import re
from datetime import datetime

from flask import Blueprint, jsonify

from ..database import get_db
from ..helpers import ApiError, json_body, sunday_arg, today
from ..services.weather_service import alerts_for_city

bp = Blueprint("status", __name__, url_prefix="/api/status")

STATUSES = ("open", "delayed", "closed", "online_only")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _latest(db, campus_id, sunday):
    """The newest update for a campus and Sunday; no update means Open."""
    return db.execute(
        """SELECT status, message, new_time, updated_by, updated_at
           FROM campus_status_updates WHERE campus_id = ? AND service_date = ?
           ORDER BY id DESC LIMIT 1""",
        (campus_id, sunday.isoformat())).fetchone()


@bp.get("")
def all_status():
    """Public view: every campus's status for the Sunday, plus weather alerts."""
    db = get_db()
    sunday = sunday_arg("Status is set per Sunday")
    campuses, weather_ok = [], True
    for c in db.execute("SELECT id, name, city FROM campuses ORDER BY name").fetchall():
        row = _latest(db, c["id"], sunday)
        alerts, ok = alerts_for_city(c["city"])
        weather_ok = weather_ok and ok
        campuses.append({
            "campus_id": c["id"], "campus": c["name"], "city": c["city"],
            "status": row["status"] if row else "open",
            "message": row["message"] if row else None,
            "new_time": row["new_time"] if row else None,
            "updated_by": row["updated_by"] if row else None,
            "updated_at": row["updated_at"] if row else None,
            "alerts": alerts,
        })
    return jsonify(service_date=sunday.isoformat(), weather_ok=weather_ok, campuses=campuses)


@bp.get("/<int:campus_id>/history")
def history(campus_id):
    """Every change for a campus and Sunday, newest first."""
    db = get_db()
    if not db.execute("SELECT 1 FROM campuses WHERE id = ?", (campus_id,)).fetchone():
        raise ApiError("Campus not found", 404)
    rows = db.execute(
        """SELECT status, message, new_time, updated_by, updated_at FROM campus_status_updates
           WHERE campus_id = ? AND service_date = ? ORDER BY id DESC""",
        (campus_id, sunday_arg("Status is set per Sunday").isoformat())).fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("/<int:campus_id>")
def set_status(campus_id):
    """Staff change a campus's status. Every change is a new row, so history is kept."""
    db = get_db()
    if not db.execute("SELECT 1 FROM campuses WHERE id = ?", (campus_id,)).fetchone():
        raise ApiError("Campus not found", 404)
    sunday = sunday_arg("Status is set per Sunday")
    if sunday < today():
        raise ApiError("That Sunday has already passed")

    data = json_body()
    status = data.get("status")
    if status not in STATUSES:
        raise ApiError("Status must be open, delayed, closed or online_only")
    message = str(data.get("message") or "").strip()
    if status != "open" and len(message) < 5:
        raise ApiError("Tell people what's happening (at least 5 characters)")
    new_time = str(data.get("new_time") or "").strip()
    if status == "delayed" and not TIME_RE.match(new_time):
        raise ApiError("Give the new start time, like 10:30")
    who = str(data.get("updated_by") or "").strip()[:60] or "Campus staff"

    db.execute(
        """INSERT INTO campus_status_updates
           (campus_id, service_date, status, message, new_time, updated_by, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (campus_id, sunday.isoformat(), status, message or None,
         new_time if status == "delayed" else None, who,
         datetime.now().isoformat(timespec="seconds")))
    db.commit()
    return jsonify(ok=True), 201
