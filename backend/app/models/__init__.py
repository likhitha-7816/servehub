"""Every table ServeHub stores, one file per area.

CREATE TABLE IF NOT EXISTS means running these again is safe: tables that
already exist (and their data) are left alone.
"""
from . import campus_status, checklist, core

SCHEMA = core.TABLES + checklist.TABLES + campus_status.TABLES
