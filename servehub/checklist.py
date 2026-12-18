"""Module 2: Sunday Readiness Checklist ("Campus Ready").

Each campus ticks off the same pre-service checklist on Sunday morning.
HQ sees every campus at a glance: Ready, In progress, Problem, or Not started.
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request

from .app import ApiError, _json, _today
from .db import get_db

bp = Blueprint("checklist", __name__, url_prefix="/api/checklist")

SCHEMA = """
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

# The checklist every campus uses. An item with no row in checklist_status is "pending".
ITEMS = [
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

STATUSES = ("done", "issue", "pending")


def init_tables(db, today):
    """Create this module's tables, the checklist items, and demo progress."""
    db.executescript(SCHEMA)
    if db.execute("SELECT COUNT(*) FROM checklist_items").fetchone()[0] == 0:
        db.executemany("INSERT INTO checklist_items (area, label, sort) VALUES (?, ?, ?)",
                       [(area, label, i) for i, (area, label) in enumerate(ITEMS)])
    if db.execute("SELECT COUNT(*) FROM checklist_status").fetchone()[0] == 0:
        _seed_demo_progress(db, upcoming_sunday(today))
    db.commit()


def _seed_demo_progress(db, sunday):
    """Give each demo campus a different state so the HQ view has something to show."""
    campus_ids = [r[0] for r in db.execute("SELECT id FROM campuses ORDER BY id")]
    item_ids = [r[0] for r in db.execute("SELECT id FROM checklist_items ORDER BY sort")]
    stamp = (datetime.now() - timedelta(minutes=20)).isoformat(timespec="seconds")  # "a little while ago"
    plans = [
        {i: "done" for i in item_ids},                       # 1st campus: all done -> Ready
        {i: "done" for i in item_ids[:6]},                   # 2nd: 6 of 10 -> In progress
        {**{i: "done" for i in item_ids[:4]}, item_ids[5]: "issue"},  # 3rd: has a problem
    ]
    for campus_id, plan in zip(campus_ids, plans):
        for item_id, status in plan.items():
            note = "Stream encoder won't connect" if status == "issue" else None
            db.execute(
                """INSERT INTO checklist_status
                   (campus_id, service_date, item_id, status, note, updated_by, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (campus_id, sunday.isoformat(), item_id, status, note, "Demo team", stamp))


def upcoming_sunday(today: date) -> date:
    """Today if it's Sunday, otherwise the next Sunday."""
    return today + timedelta(days=(6 - today.weekday()) % 7)


def campus_status(done, issues, total):
    """The one-word status HQ sees for a campus."""
    if issues:
        return "problem"
    if total and done == total:
        return "ready"
    if done == 0:
        return "not_started"
    return "in_progress"


def _service_date():
    """The Sunday being prepared: ?date=YYYY-MM-DD, or the upcoming Sunday."""
    raw = request.args.get("date")
    if not raw:
        return upcoming_sunday(_today())
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        raise ApiError("Date must look like YYYY-MM-DD")
    if d.weekday() != 6:
        raise ApiError("Checklists are for Sundays")
    return d


def _campus(db, campus_id):
    row = db.execute("SELECT id, name FROM campuses WHERE id = ?", (campus_id,)).fetchone()
    if not row:
        raise ApiError("Campus not found", 404)
    return row


@bp.get("/overview")
def overview():
    """HQ view: one summary per campus for the Sunday."""
    db = get_db()
    sunday = _service_date()
    total = db.execute("SELECT COUNT(*) FROM checklist_items").fetchone()[0]
    campuses = []
    for c in db.execute("SELECT id, name FROM campuses ORDER BY name").fetchall():
        rows = db.execute(
            """SELECT cs.status, cs.note, cs.updated_at, ci.label
               FROM checklist_status cs JOIN checklist_items ci ON ci.id = cs.item_id
               WHERE cs.campus_id = ? AND cs.service_date = ?""",
            (c["id"], sunday.isoformat())).fetchall()
        done = sum(r["status"] == "done" for r in rows)
        issues = [{"label": r["label"], "note": r["note"]} for r in rows if r["status"] == "issue"]
        campuses.append({
            "campus_id": c["id"], "campus": c["name"],
            "done": done, "issues": issues, "total": total,
            "status": campus_status(done, len(issues), total),
            "last_update": max((r["updated_at"] for r in rows), default=None),
        })
    return jsonify(service_date=sunday.isoformat(), campuses=campuses)


@bp.get("/<int:campus_id>")
def campus_checklist(campus_id):
    """One campus's full checklist, grouped by area in the browser."""
    db = get_db()
    campus = _campus(db, campus_id)
    sunday = _service_date()
    items = db.execute(
        """SELECT ci.id, ci.area, ci.label,
                  COALESCE(cs.status, 'pending') AS status, cs.note, cs.updated_by, cs.updated_at
           FROM checklist_items ci
           LEFT JOIN checklist_status cs
             ON cs.item_id = ci.id AND cs.campus_id = ? AND cs.service_date = ?
           ORDER BY ci.sort""",
        (campus_id, sunday.isoformat())).fetchall()
    return jsonify(service_date=sunday.isoformat(), campus_id=campus["id"],
                   campus=campus["name"], items=[dict(r) for r in items])


@bp.post("/<int:campus_id>/items/<int:item_id>")
def update_item(campus_id, item_id):
    """Mark one item done, flag it as an issue (needs a note), or set it back to pending."""
    db = get_db()
    _campus(db, campus_id)
    if not db.execute("SELECT 1 FROM checklist_items WHERE id = ?", (item_id,)).fetchone():
        raise ApiError("Checklist item not found", 404)
    sunday = _service_date()
    if sunday < _today():
        raise ApiError("That Sunday has already passed")

    data = _json()
    status = data.get("status")
    if status not in STATUSES:
        raise ApiError("Status must be done, issue or pending")
    note = str(data.get("note") or "").strip()
    if status == "issue" and len(note) < 3:
        raise ApiError("Please describe the problem")
    who = str(data.get("updated_by") or "").strip()[:60] or "Campus team"

    if status == "pending":
        db.execute("DELETE FROM checklist_status WHERE campus_id = ? AND service_date = ? AND item_id = ?",
                   (campus_id, sunday.isoformat(), item_id))
    else:
        db.execute(
            """INSERT INTO checklist_status
               (campus_id, service_date, item_id, status, note, updated_by, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (campus_id, service_date, item_id)
               DO UPDATE SET status = excluded.status, note = excluded.note,
                             updated_by = excluded.updated_by, updated_at = excluded.updated_at""",
            (campus_id, sunday.isoformat(), item_id, status, note if status == "issue" else None,
             who, datetime.now().isoformat(timespec="seconds")))
    db.commit()
    return jsonify(ok=True)
