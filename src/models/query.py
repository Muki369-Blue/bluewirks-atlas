from __future__ import annotations

import msgspec


class Filters(msgspec.Struct):
    modality: list[str] | None = None
    type: list[str] | None = None
    domain: list[str] | None = None
    tags_any: list[str] | None = None
    tags_all: list[str] | None = None
    provenance_source: list[str] | None = None
    min_confidence: float | None = None
    time_range: tuple[str, str] | None = None


class QuerySpec(msgspec.Struct):
    query_text: str
    top_k: int = 20
    cursor: str | None = None
    order: str = "relevance"
    include_tombstoned: bool = False
    filters: Filters | None = None
