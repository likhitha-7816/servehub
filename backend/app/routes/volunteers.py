"""List, search and add volunteers."""
import re
import sqlite3

from flask import Blueprint, jsonify, request

from ..database import get_db
from ..helpers import ApiError, int_arg, json_body

bp = Blueprint("volunteers", __name__, url_prefix="/api/volunteers")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@bp.get("")
def list_volunteers():
    clauses, params = [], []
    for col in ("campus_id", "team_id"):
        val = int_arg(col)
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


@bp.post("")
def create_volunteer():
    data = json_body()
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
