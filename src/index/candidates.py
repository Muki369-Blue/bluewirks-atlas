from __future__ import annotations

import sqlite3
from typing import Iterable

from models.query import Filters


def select_candidates(
    conn: sqlite3.Connection,
    query_text: str,
    filters: Filters | None,
    include_tombstoned: bool,
    prefilter_min: int,
    fallback_cap: int,
) -> list[sqlite3.Row]:
    fts_rows = fts_prefilter(conn, query_text, filters, include_tombstoned)
    candidates = {(row["id"], row["version"]): row for row in fts_rows}
    if len(fts_rows) < prefilter_min:
        fallback_rows = fallback_scan(conn, filters, include_tombstoned, fallback_cap)
        for row in fallback_rows:
            key = (row["id"], row["version"])
            if key not in candidates:
                candidates[key] = row
    return list(candidates.values())


def fts_prefilter(
    conn: sqlite3.Connection,
    query_text: str,
    filters: Filters | None,
    include_tombstoned: bool,
) -> list[sqlite3.Row]:
    base_sql = (
        "SELECT mu.* FROM memory_units mu "
        "JOIN memory_units_fts ON memory_units_fts.rowid = mu.rowid "
        "WHERE memory_units_fts MATCH ?"
    )
    clauses, params = _filter_clauses(filters, include_tombstoned)
    sql = base_sql
    if clauses:
        sql += " AND " + " AND ".join(clauses)
    try:
        cursor = conn.execute(sql, [query_text, *params])
        return cursor.fetchall()
    except sqlite3.OperationalError:
        return []


def fallback_scan(
    conn: sqlite3.Connection,
    filters: Filters | None,
    include_tombstoned: bool,
    fallback_cap: int,
) -> list[sqlite3.Row]:
    base_sql = "SELECT mu.* FROM memory_units mu"
    clauses, params = _filter_clauses(filters, include_tombstoned)
    sql = base_sql
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY mu.temporal_created_at DESC, mu.id ASC, mu.version DESC"
    sql += " LIMIT ?"
    cursor = conn.execute(sql, [*params, fallback_cap])
    return cursor.fetchall()


def _filter_clauses(filters: Filters | None, include_tombstoned: bool) -> tuple[list[str], list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    clauses.append("mu.temporal_updated_at IS NULL")
    if not include_tombstoned:
        clauses.append("mu.tombstoned = 0")
    if filters is None:
        return clauses, params
    if filters.type:
        placeholders = ",".join("?" for _ in filters.type)
        clauses.append(f"mu.type IN ({placeholders})")
        params.extend(filters.type)
    if filters.modality:
        placeholders = ",".join("?" for _ in filters.modality)
        clauses.append(f"mu.modality IN ({placeholders})")
        params.extend(filters.modality)
    if filters.domain:
        placeholders = ",".join("?" for _ in filters.domain)
        clauses.append(f"mu.metadata_domain IN ({placeholders})")
        params.extend(filters.domain)
    if filters.provenance_source:
        placeholders = ",".join("?" for _ in filters.provenance_source)
        clauses.append(f"mu.provenance_source IN ({placeholders})")
        params.extend(filters.provenance_source)
    if filters.min_confidence is not None:
        clauses.append("mu.provenance_confidence >= ?")
        params.append(filters.min_confidence)
    if filters.time_range is not None:
        clauses.append("mu.temporal_created_at BETWEEN ? AND ?")
        params.extend([filters.time_range[0], filters.time_range[1]])
    if filters.tags_any:
        placeholders = ",".join("?" for _ in filters.tags_any)
        clauses.append(
            "EXISTS (SELECT 1 FROM memory_tags mt WHERE mt.memory_id = mu.id "
            "AND mt.version = mu.version AND mt.tag IN (" + placeholders + "))"
        )
        params.extend(filters.tags_any)
    if filters.tags_all:
        for tag in filters.tags_all:
            clauses.append(
                "EXISTS (SELECT 1 FROM memory_tags mt WHERE mt.memory_id = mu.id "
                "AND mt.version = mu.version AND mt.tag = ?)"
            )
            params.append(tag)
    return clauses, params
