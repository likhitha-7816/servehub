"""Tests for Module 2: Sunday Readiness Checklist."""
from datetime import date

import pytest

from servehub import create_app
from servehub.db.seed import CHECKLIST_ITEMS as ITEMS
from servehub.helpers import upcoming_sunday
from servehub.routes.checklist import campus_status

SUNDAY = "2026-12-13"


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3"), "TODAY": date(2026, 12, 13)})
    return app.test_client()


def overview_by_name(client):
    data = client.get("/api/checklist/overview").get_json()
    return {c["campus"]: c for c in data["campuses"]}


# ---- rules (no server needed) ----

@pytest.mark.parametrize("done, issues, total, expected", [
    (10, 0, 10, "ready"),
    (4, 0, 10, "in_progress"),
    (0, 0, 10, "not_started"),
    (9, 1, 10, "problem"),   # any problem beats progress
    (10, 1, 10, "problem"),
])
def test_campus_status(done, issues, total, expected):
    assert campus_status(done, issues, total) == expected


def test_upcoming_sunday():
    assert upcoming_sunday(date(2026, 12, 13)) == date(2026, 12, 13)  # Sunday stays
    assert upcoming_sunday(date(2026, 12, 14)) == date(2026, 12, 20)  # Monday -> next Sunday
    assert upcoming_sunday(date(2026, 12, 19)) == date(2026, 12, 20)  # Saturday -> tomorrow


# ---- API ----

def test_overview_shows_every_campus_with_demo_states(client):
    data = client.get("/api/checklist/overview").get_json()
    assert data["service_date"] == SUNDAY
    states = {c["campus"]: c["status"] for c in data["campuses"]}
    assert states == {"North Campus": "ready", "Midtown Campus": "in_progress", "Riverside Campus": "problem"}
    assert all(c["total"] == len(ITEMS) for c in data["campuses"])


def test_campus_checklist_lists_all_items(client):
    data = client.get("/api/checklist/2").get_json()
    assert data["campus"] == "Midtown Campus"
    assert len(data["items"]) == len(ITEMS)
    assert {i["status"] for i in data["items"]} == {"done", "pending"}


def test_ticking_every_item_makes_campus_ready(client):
    items = client.get("/api/checklist/2").get_json()["items"]
    for i in items:
        if i["status"] != "done":
            res = client.post(f"/api/checklist/2/items/{i['id']}", json={"status": "done", "updated_by": "Sam"})
            assert res.status_code == 200
    assert overview_by_name(client)["Midtown Campus"]["status"] == "ready"
    assert client.get("/api/checklist/2").get_json()["items"][-1]["updated_by"] == "Sam"


def test_reporting_a_problem_shows_on_overview(client):
    res = client.post("/api/checklist/1/items/3", json={"status": "issue", "note": "Room 2 flooded"})
    assert res.status_code == 200
    north = overview_by_name(client)["North Campus"]
    assert north["status"] == "problem"
    assert north["issues"][0]["note"] == "Room 2 flooded"


def test_undo_sets_item_back_to_pending(client):
    client.post("/api/checklist/1/items/1", json={"status": "pending"})
    north = overview_by_name(client)["North Campus"]
    assert north["done"] == len(ITEMS) - 1
    assert north["status"] == "in_progress"


def test_problem_needs_a_note(client):
    res = client.post("/api/checklist/1/items/1", json={"status": "issue", "note": " "})
    assert res.status_code == 400
    assert "describe" in res.get_json()["error"]


@pytest.mark.parametrize("url, body, status", [
    ("/api/checklist/1/items/1", {"status": "maybe"}, 400),
    ("/api/checklist/99/items/1", {"status": "done"}, 404),
    ("/api/checklist/1/items/999", {"status": "done"}, 404),
    ("/api/checklist/1/items/1?date=2026-12-06", {"status": "done"}, 400),  # past Sunday
    ("/api/checklist/1/items/1?date=2026-12-15", {"status": "done"}, 400),  # not a Sunday
])
def test_update_validation(client, url, body, status):
    assert client.post(url, json=body).status_code == status


def test_other_sunday_starts_empty(client):
    data = client.get("/api/checklist/overview?date=2026-12-20").get_json()
    assert all(c["status"] == "not_started" for c in data["campuses"])
