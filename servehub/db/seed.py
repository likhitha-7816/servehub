"""Demo data so the app looks alive on first run.

Every function here only adds what is missing (rows for empty tables, shifts for
Sundays that have none), so your own changes are never overwritten.
"""
import random
from datetime import datetime, timedelta

from ..helpers import last_sunday, upcoming_sunday

CAMPUSES = [
    ("North Campus", "Edmond, OK"),
    ("Midtown Campus", "Oklahoma City, OK"),
    ("Riverside Campus", "Tulsa, OK"),
]

TEAMS = {
    "Guest Services": ["Greeter", "Usher", "Info Desk"],
    "Kids": ["Check-in", "Small Group Leader", "Room Lead"],
    "Production": ["Camera", "Audio", "Lyrics"],
    "Worship": ["Vocals", "Keys", "Guitar"],
    "Parking": ["Lot Lead", "Traffic"],
}

FIRST = ["Ava", "Noah", "Mia", "Liam", "Zoe", "Eli", "Grace", "Caleb", "Ruth", "Isaac",
         "Leah", "Micah", "Hannah", "Josiah", "Esther", "Levi", "Naomi", "Ezra", "Lydia", "Asher"]
LAST = ["Johnson", "Nguyen", "Patel", "Garcia", "Smith", "Kim", "Brown", "Lopez",
        "Davis", "Wilson", "Martinez", "Clark", "Lewis", "Young", "Hall"]

SERVICE_TIMES = ["09:00", "11:00"]


# The checklist every campus uses on Sunday morning (Campus Ready).
CHECKLIST_ITEMS = [
    ("Doors & Safety", "Doors unlocked and greeters in place"),
    ("Doors & Safety", "First-aid kit stocked and AED checked"),
    ("Kids", "Kids rooms set up and cleaned"),
    ("Kids", "Check-in stations and label printers working"),
    ("Production", "Sound check done"),
    ("Production", "Cameras and stream tested"),
    ("Production", "Lyrics and message slides loaded"),
    ("Guest Services", "Coffee and welcome table ready"),
    ("Guest Services", "Info desk stocked"),
    ("Parking", "Parking signs and cones out"),
]


def _empty(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


def seed_all(db, today):
    if _empty(db, "campuses"):
        _seed_core(db, today)
    if _empty(db, "checklist_items"):
        db.executemany("INSERT INTO checklist_items (area, label, sort) VALUES (?, ?, ?)",
                       [(area, label, i) for i, (area, label) in enumerate(CHECKLIST_ITEMS)])
    if _empty(db, "checklist_status"):
        _seed_checklist_progress(db, upcoming_sunday(today))
    if _empty(db, "campus_status_updates"):
        _seed_campus_status(db, upcoming_sunday(today))


def _seed_core(db, today):
    rng = random.Random(42)
    db.executemany("INSERT INTO campuses (name, city) VALUES (?, ?)", CAMPUSES)
    db.executemany("INSERT INTO teams (name) VALUES (?)", [(t,) for t in TEAMS])
    campus_ids = [r[0] for r in db.execute("SELECT id FROM campuses ORDER BY id")]
    team_ids = {r["name"]: r["id"] for r in db.execute("SELECT id, name FROM teams")}

    # Volunteers: ~40 per campus, spread across teams.
    n = 0
    for cid in campus_ids:
        for _ in range(40):
            first, last = rng.choice(FIRST), rng.choice(LAST)
            team = rng.choice(list(TEAMS))
            n += 1
            db.execute(
                "INSERT INTO volunteers (first_name, last_name, email, campus_id, team_id, active)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (first, last, f"{first.lower()}.{last.lower()}{n}@example.org",
                 cid, team_ids[team], 0 if rng.random() < 0.08 else 1),
            )

    # Top up so every campus team has more active people than roles per service,
    # which guarantees each open shift has at least one available volunteer.
    for cid in campus_ids:
        for team, roles in TEAMS.items():
            have = db.execute(
                "SELECT COUNT(*) FROM volunteers WHERE campus_id=? AND team_id=? AND active=1",
                (cid, team_ids[team])).fetchone()[0]
            for _ in range(len(roles) + 2 - have):
                first, last = rng.choice(FIRST), rng.choice(LAST)
                n += 1
                db.execute(
                    "INSERT INTO volunteers (first_name, last_name, email, campus_id, team_id)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (first, last, f"{first.lower()}.{last.lower()}{n}@example.org",
                     cid, team_ids[team]))

    # Attendance: last 8 Sundays per campus, gentle upward trend.
    sunday = last_sunday(today)
    for i, cid in enumerate(campus_ids):
        base = 900 + i * 350
        for w in range(8, 0, -1):
            d = sunday - timedelta(weeks=w - 1)
            growth = (8 - w) * rng.randint(5, 20)
            adults = base + growth + rng.randint(-60, 60)
            db.execute(
                "INSERT INTO attendance (campus_id, service_date, adults, kids, online)"
                " VALUES (?, ?, ?, ?, ?)",
                (cid, d.isoformat(), adults, int(adults * rng.uniform(0.25, 0.35)),
                 int(adults * rng.uniform(1.5, 2.2))),
            )

    # Upcoming services (next 2 Sundays) with shifts.
    for wk in (1, 2):
        _add_sunday(db, sunday + timedelta(weeks=wk), rng)


def add_missing_sundays(db, today):
    """Keep the schedule from running out: add demo shifts for the next 2 Sundays.

    Only a Sunday with no services at all is filled in, so existing shifts and
    the people assigned to them never change.
    """
    for wk in (1, 2):
        day = last_sunday(today) + timedelta(weeks=wk)
        if not db.execute("SELECT 1 FROM services WHERE service_date = ?",
                          (day.isoformat(),)).fetchone():
            _add_sunday(db, day, random.Random(day.toordinal()))


def _add_sunday(db, day, rng):
    """One Sunday's services at every campus, with about 60% of the shifts filled."""
    team_ids = {r["name"]: r["id"] for r in db.execute("SELECT id, name FROM teams")}
    for cid in [r[0] for r in db.execute("SELECT id FROM campuses ORDER BY id")]:
        for t in SERVICE_TIMES:
            sid = db.execute(
                "INSERT INTO services (campus_id, service_date, start_time) VALUES (?, ?, ?)",
                (cid, day.isoformat(), t),
            ).lastrowid
            for team, roles in TEAMS.items():
                pool = [r[0] for r in db.execute(
                    "SELECT id FROM volunteers WHERE campus_id=? AND team_id=? AND active=1",
                    (cid, team_ids[team]))]
                for role in roles:
                    vid = None
                    if pool and rng.random() < 0.6:
                        vid = pool.pop(rng.randrange(len(pool)))
                    db.execute(
                        "INSERT INTO shifts (service_id, team_id, role, volunteer_id)"
                        " VALUES (?, ?, ?, ?)",
                        (sid, team_ids[team], role, vid),
                    )


def _seed_checklist_progress(db, sunday):
    """Give each demo campus a different state so the HQ view has something to show."""
    campus_ids = [r[0] for r in db.execute("SELECT id FROM campuses ORDER BY id")]
    item_ids = [r[0] for r in db.execute("SELECT id FROM checklist_items ORDER BY sort")]
    stamp = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="seconds")
    plans = [
        {i: "done" for i in item_ids},                                # 1st campus: Ready
        {i: "done" for i in item_ids[:6]},                            # 2nd: In progress
        {**{i: "done" for i in item_ids[:4]}, item_ids[5]: "issue"},  # 3rd: has a Problem
    ]
    for campus_id, plan in zip(campus_ids, plans):
        for item_id, status in plan.items():
            note = "Stream encoder won't connect" if status == "issue" else None
            db.execute(
                """INSERT INTO checklist_status
                   (campus_id, service_date, item_id, status, note, updated_by, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (campus_id, sunday.isoformat(), item_id, status, note, "Demo team", stamp))


def _seed_campus_status(db, sunday):
    """One demo update, so the Campus Status page isn't all "Open"."""
    riverside = db.execute("SELECT id FROM campuses WHERE name = 'Riverside Campus'").fetchone()
    if riverside:
        db.execute(
            """INSERT INTO campus_status_updates
               (campus_id, service_date, status, message, new_time, updated_by, updated_at)
               VALUES (?, ?, 'delayed', ?, '10:30', 'Demo team', ?)""",
            (riverside[0], sunday.isoformat(),
             "Parking lot is icy. The 9:00 service moves to 10:30.",
             datetime.now().isoformat(timespec="seconds")))
