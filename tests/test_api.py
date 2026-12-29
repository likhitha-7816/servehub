from datetime import date

import pytest

from servehub import create_app

TODAY = date(2026, 12, 13)  # a Sunday, so seed data is deterministic


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3"), "TODAY": TODAY})
    return app.test_client()


def first_open_shift(client):
    return client.get("/api/shifts?status=open").get_json()[0]


def test_index_serves_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"ServeHub" in res.data


def test_lookups(client):
    assert len(client.get("/api/campuses").get_json()) == 3
    assert {t["name"] for t in client.get("/api/teams").get_json()} >= {"Kids", "Production"}


def test_dashboard_totals(client):
    d = client.get("/api/dashboard").get_json()
    assert len(d["trend"]) == 8
    assert d["latest"]["service_date"] == "2026-12-13"
    t = d["trend"][-1]
    assert t["in_person"] == t["adults"] + t["kids"]
    assert d["open_shifts"] > 0
    assert 0 < d["fill_rate"] < 100


def test_dashboard_campus_filter_is_subset(client):
    all_ = client.get("/api/dashboard").get_json()
    one = client.get("/api/dashboard?campus_id=1").get_json()
    assert one["latest"]["in_person"] < all_["latest"]["in_person"]
    assert one["active_volunteers"] < all_["active_volunteers"]


def test_bad_query_param(client):
    res = client.get("/api/dashboard?campus_id=abc")
    assert res.status_code == 400
    assert "number" in res.get_json()["error"]


def test_volunteer_search(client):
    rows = client.get("/api/volunteers?q=example.org&campus_id=2").get_json()
    assert rows and all(r["campus_id"] == 2 for r in rows)


def test_create_volunteer_validation(client):
    ok = {"first_name": "Sam", "last_name": "Reed", "email": "sam@x.org", "campus_id": 1, "team_id": 1}
    assert client.post("/api/volunteers", json=ok).status_code == 201
    assert client.post("/api/volunteers", json=ok).status_code == 409  # duplicate email
    assert client.post("/api/volunteers", json={**ok, "email": "nope"}).status_code == 400
    assert client.post("/api/volunteers", json={**ok, "email": "a@b.co", "campus_id": 99}).status_code == 400
    assert client.post("/api/volunteers", data="not json").status_code == 400


def test_assign_and_unassign_shift(client):
    shift = first_open_shift(client)
    candidates = client.get(f"/api/shifts/{shift['id']}/candidates").get_json()
    if not candidates:  # make sure someone is eligible
        vol = {"first_name": "New", "last_name": "Helper", "email": "new@x.org",
               "campus_id": shift["campus_id"], "team_id": shift["team_id"]}
        client.post("/api/volunteers", json=vol)
        candidates = client.get(f"/api/shifts/{shift['id']}/candidates").get_json()
    vid = candidates[0]["id"]

    assert client.post(f"/api/shifts/{shift['id']}/assign", json={"volunteer_id": vid}).status_code == 200
    # can't fill twice
    assert client.post(f"/api/shifts/{shift['id']}/assign", json={"volunteer_id": vid}).status_code == 409
    # no longer a candidate for other shifts in the same service
    assert client.post(f"/api/shifts/{shift['id']}/unassign").status_code == 200
    assert any(s["id"] == shift["id"] for s in client.get("/api/shifts?status=open").get_json())


def test_assign_rejects_wrong_team(client):
    shift = first_open_shift(client)
    others = [v for v in client.get(f"/api/volunteers?campus_id={shift['campus_id']}").get_json()
              if v["team_id"] != shift["team_id"] and v["active"]]
    res = client.post(f"/api/shifts/{shift['id']}/assign", json={"volunteer_id": others[0]["id"]})
    assert res.status_code == 400


def test_no_double_booking_in_same_service(client):
    shifts = client.get("/api/shifts").get_json()
    key = lambda s: (s["team_id"], s["service_date"], s["start_time"], s["campus_id"])
    open_by_key = {key(s): s for s in shifts if not s["volunteer_id"]}
    filled, sibling = next((s, open_by_key[key(s)]) for s in shifts
                           if s["volunteer_id"] and key(s) in open_by_key)
    res = client.post(f"/api/shifts/{sibling['id']}/assign", json={"volunteer_id": filled["volunteer_id"]})
    assert res.status_code == 409


def test_record_attendance_upserts(client):
    body = {"campus_id": 1, "service_date": "2026-12-13", "adults": 1000, "kids": 300, "online": 2000}
    assert client.post("/api/attendance", json=body).status_code == 201
    d = client.get("/api/dashboard?campus_id=1").get_json()
    assert d["latest"]["in_person"] == 1300
    assert len(d["trend"]) == 8  # replaced, not duplicated


@pytest.mark.parametrize("patch", [
    {"adults": -1},
    {"service_date": "2027-01-01"},
    {"service_date": "12/13/2026"},
    {"kids": "lots"},
])
def test_record_attendance_validation(client, patch):
    body = {"campus_id": 1, "service_date": "2026-12-13", "adults": 1, "kids": 1, "online": 1, **patch}
    assert client.post("/api/attendance", json=body).status_code == 400


def test_every_open_shift_has_a_candidate(client):
    for s in client.get("/api/shifts?status=open").get_json():
        assert client.get(f"/api/shifts/{s['id']}/candidates").get_json(), s
def test_attendance_csv(client):
    res = client.get("/api/attendance.csv")
    assert res.status_code == 200
    assert res.mimetype == "text/csv"
    lines = res.get_data(as_text=True).splitlines()
    assert lines[0] == "Date,Campus,Adults,Kids,Online"
    assert len(lines) > 1


def test_schedule_never_runs_out(client):
    """Weeks later, with the same running app, the next two Sundays still have shifts."""
    before = client.get("/api/shifts").get_json()
    client.application.config["TODAY"] = date(2026, 12, 29)

    later = client.get("/api/shifts").get_json()
    assert {s["service_date"] for s in later} == {"2027-01-03", "2027-01-10"}
    assert client.get("/api/dashboard").get_json()["open_shifts"] > 0
    assert len(client.get("/api/shifts").get_json()) == len(later)  # asking again adds nothing

    client.application.config["TODAY"] = TODAY
    assert client.get("/api/shifts").get_json()[:len(before)] == before  # old shifts untouched


def test_new_sunday_does_not_change_existing_assignments(client):
    shift = first_open_shift(client)
    vid = client.get(f"/api/shifts/{shift['id']}/candidates").get_json()[0]["id"]
    client.post(f"/api/shifts/{shift['id']}/assign", json={"volunteer_id": vid})

    client.application.config["TODAY"] = date(2026, 12, 20)  # one Sunday later
    shifts = {s["id"]: s for s in client.get("/api/shifts").get_json()}
    assert {s["service_date"] for s in shifts.values()} == {"2026-12-20", "2026-12-27", "2027-01-03"}
    assert shifts[shift["id"]]["volunteer_id"] == vid
