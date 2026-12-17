"""Tier 3 access: one place that opens the SQLite database.

Every query in the project goes through a connection from here and uses
parameterized SQL (``?`` placeholders), never string formatting (IMP-2 / NFR-3).
"""
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = ROOT / "database" / "schema.sql"
DEFAULT_DB = ROOT / "database" / "quiz_system.db"


def connect(path=None):
    """Open a connection with foreign keys on and rows readable by column name."""
    db_path = str(path or os.environ.get("QUIZ_DB", DEFAULT_DB))
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn):
    """Create (or re-create) the 4 tables from database/schema.sql."""
    conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON")
    conn.commit()


def row_to_dict(row):
    return dict(row) if row is not None else None
