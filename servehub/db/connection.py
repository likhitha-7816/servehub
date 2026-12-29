"""Opening and closing the SQLite database file.

Every request gets one connection (kept in Flask's `g`), closed when the request ends.
"""
import sqlite3

from flask import current_app, g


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
