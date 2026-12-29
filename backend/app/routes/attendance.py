"""Record Sunday attendance and download it as a spreadsheet (CSV)."""
import csv
import io
from datetime import date

from flask import Blueprint, Response, jsonify

from ..database import get_db
from ..helpers import ApiError, json_body, today

bp = Blueprint("attendance", __name__, url_prefix="/api")


@bp.post("/attendance")
def record_attendance():
    data = json_body()
    try:
        campus_id = int(data.get("campus_id"))
        service_date = date.fromisoformat(str(data.get("service_date")))
        counts = {k: int(data.get(k)) for k in ("adults", "kids", "online")}
    except (TypeError, ValueError):
        raise ApiError("Campus, date (YYYY-MM-DD) and whole-number counts are required")
    if any(v < 0 for v in counts.values()):
        raise ApiError("Counts cannot be negative")
    if service_date > today():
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


@bp.get("/attendance.csv")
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
