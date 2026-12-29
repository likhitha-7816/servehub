"""The database layer: connection, tables and demo data.

Route files only need `from ..db import get_db`.
"""
from datetime import date

from .connection import close_db, get_db
from .schema import SCHEMA
from .seed import add_missing_sundays, seed_all

__all__ = ["get_db", "close_db", "init_db", "refresh_schedule"]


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
