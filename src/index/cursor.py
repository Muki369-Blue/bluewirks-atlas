from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime
from typing import Any

from atlas.errors import ValidationError
from models.query import Filters, QuerySpec


def compute_query_hash(spec: QuerySpec) -> str:
    canonical = _canonical_query(spec)
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def encode_cursor(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def decode_cursor(cursor: str) -> dict[str, Any]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("utf-8"))
        return json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("invalid cursor") from exc


def validate_cursor(cursor: str, spec: QuerySpec) -> dict[str, Any]:
    payload = decode_cursor(cursor)
    expected_hash = compute_query_hash(spec)
    if payload.get("qhash") != expected_hash:
        raise ValidationError("cursor does not match query")
    if payload.get("order") != spec.order:
        raise ValidationError("cursor order mismatch")
    return payload


def apply_cursor(
    ranked: list[tuple[Any, float | None]],
    order: str,
    payload: dict[str, Any],
) -> list[tuple[Any, float | None]]:
    if order == "relevance":
        cursor_key = _relevance_key_from_payload(payload)
        return [item for item in ranked if _relevance_key(item) > cursor_key]
    cursor_key = _recency_key_from_payload(payload)
    return [item for item in ranked if _recency_key(item) > cursor_key]


def build_next_cursor(
    spec: QuerySpec,
    last_row: Any,
    last_score: float | None,
) -> str:
    payload: dict[str, Any] = {
        "qhash": compute_query_hash(spec),
        "order": spec.order,
        "last_created_at": last_row["temporal_created_at"],
        "last_id": last_row["id"],
        "last_version": last_row["version"],
    }
    if spec.order == "relevance":
        payload["last_score"] = last_score
    return encode_cursor(payload)


def _canonical_query(spec: QuerySpec) -> dict[str, Any]:
    filters = spec.filters or Filters()
    return {
        "query_text": spec.query_text,
        "top_k": spec.top_k,
        "order": spec.order,
        "include_tombstoned": spec.include_tombstoned,
        "filters": {
            "modality": _sorted_list(filters.modality),
            "type": _sorted_list(filters.type),
            "domain": _sorted_list(filters.domain),
            "tags_any": _sorted_list(filters.tags_any),
            "tags_all": _sorted_list(filters.tags_all),
            "provenance_source": _sorted_list(filters.provenance_source),
            "min_confidence": filters.min_confidence,
            "time_range": list(filters.time_range) if filters.time_range else None,
        },
    }


def _sorted_list(values: list[str] | None) -> list[str] | None:
    if not values:
        return None
    return sorted(values)


def _to_timestamp(value: str) -> float:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def _relevance_key(item: tuple[Any, float | None]) -> tuple[float, float, str, int]:
    row, score = item
    created_at = _to_timestamp(row["temporal_created_at"])
    return (-float(score), -created_at, row["id"], -row["version"])


def _recency_key(item: tuple[Any, float | None]) -> tuple[float, str, int]:
    row, _score = item
    created_at = _to_timestamp(row["temporal_created_at"])
    return (-created_at, row["id"], -row["version"])


def _relevance_key_from_payload(payload: dict[str, Any]) -> tuple[float, float, str, int]:
    created_at = _to_timestamp(payload["last_created_at"])
    return (
        -float(payload["last_score"]),
        -created_at,
        payload["last_id"],
        -int(payload["last_version"]),
    )


def _recency_key_from_payload(payload: dict[str, Any]) -> tuple[float, str, int]:
    created_at = _to_timestamp(payload["last_created_at"])
    return (-created_at, payload["last_id"], -int(payload["last_version"]))
