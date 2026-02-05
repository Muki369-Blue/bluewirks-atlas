from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1


def open_connection(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    schema_path = Path(__file__).with_name("schema.sql")
    current_version = conn.execute("PRAGMA user_version;").fetchone()[0]
    if current_version == 0:
        conn.executescript(schema_path.read_text(encoding="utf-8"))
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
        return
    if current_version != SCHEMA_VERSION:
        raise RuntimeError(f"Unsupported Atlas schema version: {current_version}")
