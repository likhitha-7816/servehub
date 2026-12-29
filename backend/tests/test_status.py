"""Tests for Module 3: Weather & Closure Status.

Weather is faked with WEATHER_FETCH, so these tests never call the internet.
"""
from datetime import date

import pytest

from app import create_app
from app.services import weather_service

ICE = [{"event": "Winter Storm Warning", "headline": "Ice expected", "severity": "Severe", "ends": None}]


def make_client(tmp_path, fetch):
    weather_service._alert_cache.clear()  # the cache is module-wide; start each test fresh
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3"),
                      "TODAY": date(2026, 12, 13), "WEATHER_FETCH": fetch})
    return app.test_client()


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path, lambda lat, lon: [])


def by_name(client):
    return {c["campus"]: c for c in client.get("/api/status").get_json()["campuses"]}


def test_campuses_default_to_open_except_demo(client):
    data = client.get("/api/status").get_json()
    assert data["service_date"] == "2026-12-13"
    assert data["weather_ok"] is True
    states = {c["campus"]: c["status"] for c in data["campuses"]}
    assert states == {"North Campus": "open", "Midtown Campus": "open", "Riverside Campus": "delayed"}


def test_publish_closed_shows_for_everyone(client):
    res = client.post("/api/status/1", json={"status": "closed", "message": "Power outage on campus", "updated_by": "Pat"})
    assert res.status_code == 201
    north = by_name(client)["North Campus"]
    assert north["status"] == "closed"
    assert north["message"] == "Power outage on campus"
    assert north["updated_by"] == "Pat"


def test_delayed_needs_a_new_time(client):
    body = {"status": "delayed", "message": "Icy roads this morning"}
    assert client.post("/api/status/1", json=body).status_code == 400
    assert client.post("/api/status/1", json={**body, "new_time": "25:00"}).status_code == 400
    assert client.post("/api/status/1", json={**body, "new_time": "10:30"}).status_code == 201
    assert by_name(client)["North Campus"]["new_time"] == "10:30"


def test_history_keeps_every_change_newest_first(client):
    client.post("/api/status/2", json={"status": "online_only", "message": "Snow day, join online"})
    client.post("/api/status/2", json={"status": "open"})
    rows = client.get("/api/status/2/history").get_json()
    assert [r["status"] for r in rows] == ["open", "online_only"]
    assert by_name(client)["Midtown Campus"]["status"] == "open"


@pytest.mark.parametrize("url, body, code", [
    ("/api/status/1", {"status": "partly-open"}, 400),
    ("/api/status/1", {"status": "closed", "message": "no"}, 400),       # message too short
    ("/api/status/99", {"status": "open"}, 404),
    ("/api/status/1?date=2026-12-06", {"status": "open"}, 400),        # past Sunday
    ("/api/status/1?date=2026-12-16", {"status": "open"}, 400),        # not a Sunday
])
def test_validation(client, url, body, code):
    assert client.post(url, json=body).status_code == code


def test_open_needs_no_message(client):
    assert client.post("/api/status/3", json={"status": "open"}).status_code == 201
    assert by_name(client)["Riverside Campus"]["status"] == "open"


def test_weather_alerts_attach_to_campuses(tmp_path):
    client = make_client(tmp_path, lambda lat, lon: ICE)
    north = by_name(client)["North Campus"]
    assert north["alerts"][0]["event"] == "Winter Storm Warning"


def test_weather_failure_does_not_break_the_page(tmp_path):
    def broken(lat, lon):
        raise OSError("no internet")
    client = make_client(tmp_path, broken)
    res = client.get("/api/status")
    assert res.status_code == 200
    data = res.get_json()
    assert data["weather_ok"] is False
    assert all(c["alerts"] == [] for c in data["campuses"])


def test_weather_is_cached(tmp_path):
    calls = []
    client = make_client(tmp_path, lambda lat, lon: calls.append((lat, lon)) or [])
    client.get("/api/status")
    client.get("/api/status")
    assert len(calls) == 3  # once per campus city, not once per page load
