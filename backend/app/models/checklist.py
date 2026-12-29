"""Campus Ready tables: the Sunday checklist and each campus's progress."""

TABLES = """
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
"""
