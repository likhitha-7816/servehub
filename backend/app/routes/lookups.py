"""Short lists the page needs for its dropdowns."""
from flask import Blueprint, jsonify

from ..database import get_db

bp = Blueprint("lookups", __name__, url_prefix="/api")


@bp.get("/campuses")
def campuses():
    rows = get_db().execute("SELECT id, name, city FROM campuses ORDER BY name")
    return jsonify([dict(r) for r in rows])


@bp.get("/teams")
def teams():
    rows = get_db().execute("SELECT id, name FROM teams ORDER BY name")
    return jsonify([dict(r) for r in rows])
