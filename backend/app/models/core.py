"""Core tables: campuses, teams, volunteers, services, shifts and attendance."""

TABLES = """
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
