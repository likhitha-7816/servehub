"""Every table ServeHub stores, in one place.

CREATE TABLE IF NOT EXISTS means running this again is safe: tables that
already exist (and their data) are left alone.
"""

SCHEMA = """
-- ---------- core: campuses, teams, people, Sundays ----------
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

-- ---------- Campus Ready: Sunday checklist ----------
CREATE TABLE IF NOT EXISTS checklist_items (
    id INTEGER PRIMARY KEY,
    area TEXT NOT NULL,
    label TEXT NOT NULL,
    sort INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS checklist_status (
    id INTEGER PRIMARY KEY,
    campus_id INTEGER NOT NULL REFERENCES campuses(id),
    service_date TEXT NOT NULL,
    item_id INTEGER NOT NULL REFERENCES checklist_items(id),
    status TEXT NOT NULL CHECK (status IN ('done', 'issue')),
    note TEXT,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (campus_id, service_date, item_id)
);

-- ---------- Campus Status: open / delayed / closed, with history ----------
CREATE TABLE IF NOT EXISTS campus_status_updates (
    id INTEGER PRIMARY KEY,
    campus_id INTEGER NOT NULL REFERENCES campuses(id),
    service_date TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'delayed', 'closed', 'online_only')),
    message TEXT,
    new_time TEXT,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""
