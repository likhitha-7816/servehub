"""Campus Status table: open / delayed / closed, one row per change (history)."""

TABLES = """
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
