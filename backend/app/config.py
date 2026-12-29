"""Settings: where the project's folders and database are."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the project folder
SEEDS_DIR = ROOT / "backend" / "seeds"
STATIC_DIR = ROOT / "frontend" / "static"
TEMPLATES_DIR = ROOT / "frontend" / "templates"

# Set DATABASE_PATH to keep the database somewhere else.
DATABASE = os.environ.get("DATABASE_PATH") or str(ROOT / "data" / "servehub.sqlite3")
