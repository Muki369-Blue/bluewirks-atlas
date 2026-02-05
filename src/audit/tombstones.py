from __future__ import annotations

from datetime import datetime, timezone
import sqlite3


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def is_tombstoned(conn: sqlite3.Connection, memory_id: str) -> bool:
    cursor = conn.execute(
        "SELECT 1 FROM audit_tombstones WHERE id = ? LIMIT 1", (memory_id,)
    )
    return cursor.fetchone() is not None


def insert_tombstone(
    conn: sqlite3.Connection,
    memory_id: str,
    reason: str,
    actor_id: str | None = None,
) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO audit_tombstones(id, tombstoned_at, reason, actor_id) VALUES (?, ?, ?, ?)",
        (memory_id, _utc_now(), reason, actor_id),
    )
    conn.execute(
        "UPDATE memory_units SET tombstoned = 1 WHERE id = ?",
        (memory_id,),
    )
