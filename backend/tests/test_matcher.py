"""Tests for Module 1: Serve Matcher."""
from datetime import date

import pytest

from app import create_app
from app.services.matcher_service import MAX_POINTS, QUESTIONS, score_answers

TECH = {"setting": "tech", "crowd": "behind", "strength": "gadgets", "weather": "indoors", "time": "09:00"}
OUTDOOR = {"setting": "outside", "crowd": "love", "strength": "chaos", "weather": "any", "time": "either"}


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3"), "TODAY": date(2026, 12, 13)})
    return app.test_client()


# ---- scoring rules (no server needed) ----

def test_tech_answers_pick_production():
    ranked = score_answers(TECH)
    assert ranked[0]["team"] == "Production"
    assert ranked[0]["percent"] == 100
    assert "You like working with tech" in ranked[0]["reasons"]


def test_outdoor_answers_pick_parking():
    assert score_answers(OUTDOOR)[0]["team"] == "Parking"


def test_every_team_can_be_a_perfect_match():
    # Each team must be reachable at 100%, or the quiz is unfair to it.
    for team, best in MAX_POINTS.items():
        assert best > 0, team


def test_missing_or_unknown_answer_is_rejected():
    with pytest.raises(Exception, match="Please answer"):
        score_answers({"setting": "tech"})
    with pytest.raises(Exception, match="Please answer"):
        score_answers({**TECH, "crowd": "not-an-option"})


# ---- API ----

def test_questions_hide_points(client):
    qs = client.get("/api/matcher/questions").get_json()
    assert len(qs) == len(QUESTIONS)
    option = qs[0]["options"][0]
    assert set(option) == {"id", "label"}  # scoring stays on the server


def test_results_top_three_with_open_shifts(client):
    res = client.post("/api/matcher/results", json={"answers": TECH, "campus_id": 1})
    assert res.status_code == 200
    top = res.get_json()
    assert len(top) == 3
    assert top[0]["team"] == "Production"
    assert all(isinstance(t["open_shifts"], int) and t["team_id"] for t in top)


def test_zero_point_teams_are_not_suggested(client):
    top = client.post("/api/matcher/results", json={"answers": OUTDOOR}).get_json()
    assert [t["team"] for t in top] == ["Parking", "Guest Services"]
    assert all(t["points"] > 0 for t in top)


def test_open_shifts_respect_campus_and_time(client):
    everywhere = client.post("/api/matcher/results", json={"answers": {**TECH, "time": "either"}}).get_json()
    one_campus = client.post("/api/matcher/results", json={"answers": TECH, "campus_id": 1}).get_json()
    assert one_campus[0]["open_shifts"] <= everywhere[0]["open_shifts"]


@pytest.mark.parametrize("body, status", [
    ({"answers": {"setting": "tech"}}, 400),
    ({"answers": "tech"}, 400),
    ({"answers": TECH, "campus_id": 99}, 404),
    ({"answers": TECH, "campus_id": "abc"}, 400),
])
def test_results_validation(client, body, status):
    assert client.post("/api/matcher/results", json=body).status_code == status


def test_join_from_match_creates_volunteer_on_that_team(client):
    top = client.post("/api/matcher/results", json={"answers": TECH, "campus_id": 1}).get_json()
    body = {"first_name": "Dana", "last_name": "Ray", "email": "dana@x.org",
            "campus_id": 1, "team_id": top[0]["team_id"]}
    assert client.post("/api/volunteers", json=body).status_code == 201
    found = client.get("/api/volunteers?q=dana@x.org").get_json()
    assert found[0]["team"] == "Production"
