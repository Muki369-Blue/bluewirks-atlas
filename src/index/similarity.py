from __future__ import annotations

from datetime import datetime
import sqlite3
from typing import Iterable

import numpy as np


def rank_candidates(
    candidates: Iterable[sqlite3.Row],
    query_vector: list[float],
    order: str,
) -> list[tuple[sqlite3.Row, float | None]]:
    if order == "recency":
        ranked = [(row, None) for row in candidates]
        ranked.sort(key=_recency_key)
        return ranked
    query_arr = np.asarray(query_vector, dtype=np.float32)
    ranked = []
    for row in candidates:
        candidate_arr = np.frombuffer(row["embedding"], dtype=np.float32)
        score = _cosine_similarity(query_arr, candidate_arr)
        ranked.append((row, score))
    ranked.sort(key=_relevance_key)
    return ranked


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


def _to_timestamp(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def _relevance_key(item: tuple[sqlite3.Row, float]) -> tuple[float, float, str, int]:
    row, score = item
    created_at = _to_timestamp(row["temporal_created_at"])
    return (-score, -created_at, row["id"], -row["version"])


def _recency_key(item: tuple[sqlite3.Row, float | None]) -> tuple[float, str, int]:
    row, _score = item
    created_at = _to_timestamp(row["temporal_created_at"])
    return (-created_at, row["id"], -row["version"])
