"""Module 3: Campus Weather & Closure Status ("Campus Status").

Staff set each campus to Open, Delayed, Closed or Online only for a Sunday,
with a message for the public. Every change is kept as history. Live severe
weather alerts for each campus come from the free US National Weather Service.
"""
import json
import re
import time
import urllib.request
from datetime import date, datetime

from flask import Blueprint, current_app, jsonify, request

from .app import ApiError, _json, _today
from .checklist import upcoming_sunday
from .db import get_db

bp = Blueprint("status", __name__, url_prefix="/api/status")

SCHEMA = """
CREATE TABLE IF NOT EXISTS campus_status_updates (
    id INTEGER PRIMARY KEY,
    campus_id INTEGER NOT NULL REFERENCES campuses(id),
    service_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'delayed', 'closed', 'online_only')),
    message TEXT,
    new_time TEXT,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

STATUSES = ("open", "delayed", "closed", "online_only")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

# Map location for each demo campus city, used to ask for weather alerts.
CITY_POINTS = {
    "Edmond, OK": (35.6528, -97.4781),
    "Oklahoma City, OK": (35.4676, -97.5164),
    "Tulsa, OK": (36.1540, -95.9928),
}

ALERTS_URL = "https://api.weather.gov/alerts/active?point={lat},{lon}"
CACHE_SECONDS = 300
_alert_cache = {}  # city -> (fetched_at, alerts)


def init_tables(db, today):
    """Create this module's table, plus one demo update so the page isn't all "Open"."""
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM campus_status_updates").fetchone()[0] == 0:
        riverside = db.execute("SELECT id FROM campuses WHERE name = 'Riverside Campus'").fetchone()
        if riverside:
            db.execute(
                """INSERT INTO campus_status_updates
                   (campus_id, service_date, status, message, new_time, updated_by, updated_at)
                   VALUES (?, ?, 'delayed', ?, '10:30', 'Demo team', ?)""",
                (riverside[0], upcoming_sunday(today).isoformat(),
                 "Parking lot is icy. The 9:00 service moves to 10:30.",
                 datetime.now().isoformat(timespec="seconds")))
    db.commit()


# ---------- weather alerts ----------

def fetch_alerts(lat, lon):
    """Ask the National Weather Service for active alerts at a point."""
    req = urllib.request.Request(
        ALERTS_URL.format(lat=lat, lon=lon),
        headers={"User-Agent": "ServeHub church-ops demo app", "Accept": "application/geo+json"},
    )
    with urllib.request.urlopen(req, timeout=5) as res:
        data = json.load(res)
    return [
        {"event": f["properties"].get("event"),
         "headline": f["properties"].get("headline"),
         "severity": f["properties"].get("severity"),
         "ends": f["properties"].get("ends") or f["properties"].get("expires")}
        for f in data.get("features", [])
    ]


def alerts_for_city(city):
    """Alerts for a campus city, cached for 5 minutes. Returns (alerts, ok)."""
    if city not in CITY_POINTS:
        return [], True
    hit = _alert_cache.get(city)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1], True
    fetch = current_app.config.get("WEATHER_FETCH", fetch_alerts)
    try:
        alerts = fetch(*CITY_POINTS[city])
    except Exception:
        return [], False  # weather is a bonus; the status page still works without it
    _alert_cache[city] = (time.time(), alerts)
    return alerts, True


# ---------- campus status ----------

def _service_date():
    raw = request.args.get("date")
    if not raw:
        return upcoming_sunday(_today())
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        raise ApiError("Date must look like YYYY-MM-DD")
    if d.weekday() != 6:
        raise ApiError("Status is set per Sunday")
    return d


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
    sunday = _service_date()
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
        (campus_id, _service_date().isoformat())).fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("/<int:campus_id>")
def set_status(campus_id):
    """Staff change a campus's status. Every change is a new row, so history is kept."""
    db = get_db()
    if not db.execute("SELECT 1 FROM campuses WHERE id = ?", (campus_id,)).fetchone():
        raise ApiError("Campus not found", 404)
    sunday = _service_date()
    if sunday < _today():
        raise ApiError("That Sunday has already passed")

    data = _json()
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
