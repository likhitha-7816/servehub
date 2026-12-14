"""SQLite schema and demo seed data for ServeHub."""
import random
import sqlite3
from datetime import date, timedelta

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS campuses (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    city TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS volunteers (
    id INTEGER PRIMARY KEY,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    campus_id INTEGER NOT NULL REFERENCES campuses(id),
    team_id INTEGER NOT NULL REFERENCES teams(id),
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY,
    campus_id INTEGER NOT NULL REFERENCES campuses(id),
    service_date TEXT NOT NULL,
    start_time TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shifts (
    id INTEGER PRIMARY KEY,
    service_id INTEGER NOT NULL REFERENCES services(id),
    team_id INTEGER NOT NULL REFERENCES teams(id),
    role TEXT NOT NULL,
    volunteer_id INTEGER REFERENCES volunteers(id)
);
CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY,
    campus_id INTEGER NOT NULL REFERENCES campuses(id),
    service_date TEXT NOT NULL,
    adults INTEGER NOT NULL CHECK (adults >= 0),
    kids INTEGER NOT NULL CHECK (kids >= 0),
    online INTEGER NOT NULL CHECK (online >= 0),
    UNIQUE (campus_id, service_date)
);
"""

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


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def last_sunday(today: date) -> date:
    return today - timedelta(days=(today.weekday() + 1) % 7)


def init_db(seed: bool = True, today: date | None = None):
    db = get_db()
    db.executescript(SCHEMA)
    if seed and db.execute("SELECT COUNT(*) FROM campuses").fetchone()[0] == 0:
        seed_db(db, today or date.today())
    db.commit()


def seed_db(db, today: date):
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

    # Upcoming services (next 2 Sundays) with shifts, about 60% pre-filled.
    for wk in (1, 2):
        d = sunday + timedelta(weeks=wk)
        for cid in campus_ids:
            for t in SERVICE_TIMES:
                sid = db.execute(
                    "INSERT INTO services (campus_id, service_date, start_time) VALUES (?, ?, ?)",
                    (cid, d.isoformat(), t),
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
