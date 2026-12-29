"""Dashboard numbers: attendance trend, volunteers and how full the schedule is."""
from flask import Blueprint, jsonify

from ..database import get_db
from ..helpers import int_arg, today

bp = Blueprint("dashboard", __name__, url_prefix="/api")


@bp.get("/dashboard")
def dashboard():
    db = get_db()
    campus_id = int_arg("campus_id")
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
    shift_params = [today().isoformat()] + ([campus_id] if campus_id else [])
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
