from __future__ import annotations

import sqlite3


def insert_tags(conn: sqlite3.Connection, memory_id: str, version: int, tags: list[str] | None) -> None:
    if not tags:
        return
    rows = [(memory_id, version, tag) for tag in tags]
    conn.executemany(
        "INSERT INTO memory_tags(memory_id, version, tag) VALUES (?, ?, ?)", rows
    )


def fetch_tags(conn: sqlite3.Connection, memory_id: str, version: int) -> list[str]:
    cursor = conn.execute(
        "SELECT tag FROM memory_tags WHERE memory_id = ? AND version = ? ORDER BY tag ASC",
        (memory_id, version),
    )
    return [row["tag"] for row in cursor.fetchall()]
