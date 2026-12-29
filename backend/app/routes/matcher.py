"""Module 1: Serve Matcher ("Find Your Team").

A short quiz that suggests which serve team fits a new volunteer best.
The questions and scoring rules are in services/matcher_service.py.
"""
from flask import Blueprint, jsonify

from ..database import get_db
from ..helpers import ApiError, json_body, today
from ..services.matcher_service import QUESTIONS, score_answers

bp = Blueprint("matcher", __name__, url_prefix="/api/matcher")


@bp.get("/questions")
def questions():
    """The quiz for the browser: question and option text only, no points."""
    return jsonify([
        {"id": q["id"], "text": q["text"],
         "options": [{"id": o["id"], "label": o["label"]} for o in q["options"]]}
        for q in QUESTIONS
    ])


@bp.post("/results")
def results():
    """Score the answers and return the top 3 teams, with open shifts for each."""
    data = json_body()
    answers = data.get("answers")
    if not isinstance(answers, dict):
        raise ApiError("'answers' must be an object of question id to option id")
    campus_id = data.get("campus_id")
    db = get_db()
    if campus_id is not None:
        try:
            campus_id = int(campus_id)
        except (TypeError, ValueError):
            raise ApiError("Campus must be a number")
        if not db.execute("SELECT 1 FROM campuses WHERE id = ?", (campus_id,)).fetchone():
            raise ApiError("Campus not found", 404)

    # Up to 3 teams, skipping any that scored nothing (a "0% match" helps no one).
    ranked = score_answers(answers)
    top = [r for r in ranked if r["points"] > 0][:3] or ranked[:1]

    # Show how many open shifts each suggested team has, so the match leads to action.
    time = answers.get("time")
    team_ids = {r["name"]: r["id"] for r in db.execute("SELECT id, name FROM teams")}
    for r in top:
        r["team_id"] = team_ids.get(r["team"])
        sql = """SELECT COUNT(*) FROM shifts sh JOIN services s ON s.id = sh.service_id
                 WHERE sh.team_id = ? AND sh.volunteer_id IS NULL AND s.service_date >= ?"""
        params = [r["team_id"], today().isoformat()]
        if campus_id:
            sql += " AND s.campus_id = ?"
            params.append(campus_id)
        if time in ("09:00", "11:00"):
            sql += " AND s.start_time = ?"
            params.append(time)
        r["open_shifts"] = db.execute(sql, params).fetchone()[0]
    return jsonify(top)
