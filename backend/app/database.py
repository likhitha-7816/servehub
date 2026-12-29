"""The SQLite database: opening, closing and first-time setup.

Every request gets one connection (kept in Flask's `g`), closed when the request ends.
"""
import sqlite3
from datetime import date

from flask import current_app, g

from .models import SCHEMA
from .services.seed_service import add_missing_sundays, seed_all


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row          # rows act like dicts: row["name"]
        g.db.execute("PRAGMA foreign_keys = ON")  # SQLite checks REFERENCES only when asked
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(today: date | None = None, seed: bool = True):
    """Create any missing tables, then fill empty ones with demo data."""
    db = get_db()
    db.executescript(SCHEMA)
    if seed:
        seed_all(db, today or date.today())
    db.commit()


def refresh_schedule(today: date):
    """Add demo shifts for upcoming Sundays that have none yet."""
    db = get_db()
    db.execute("BEGIN IMMEDIATE")  # one writer at a time, so a Sunday is never added twice
    add_missing_sundays(db, today)
    db.commit()
