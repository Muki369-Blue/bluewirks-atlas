from __future__ import annotations

from typing import Iterable

import msgspec

from atlas.errors import ValidationError
from models.memory import MemoryUnitInput
from models.query import Filters, QuerySpec

ALLOWED_TYPES = {"observation", "analysis", "decision", "artifact", "annotation"}
ALLOWED_MODALITIES = {"text", "code", "audio", "image", "structured"}
ALLOWED_PROVENANCE_SOURCES = {"human", "scribe", "system"}
ALLOWED_ORDER = {"relevance", "recency"}


def parse_memory_input(data: object) -> MemoryUnitInput:
    try:
        return msgspec.convert(data, type=MemoryUnitInput, strict=True)
    except msgspec.ValidationError as exc:
        raise ValidationError(str(exc)) from exc


def parse_query_spec(data: object) -> QuerySpec:
    try:
        return msgspec.convert(data, type=QuerySpec, strict=True)
    except msgspec.ValidationError as exc:
        raise ValidationError(str(exc)) from exc


def normalize_tags(tags: list[str] | None) -> list[str] | None:
    if not tags:
        return None
    normalized = []
    seen = set()
    for tag in tags:
        cleaned = tag.strip().lower()
        if not cleaned:
            continue
        if cleaned in seen:
            continue
        seen.add(cleaned)
        normalized.append(cleaned)
    return normalized or None


def validate_memory_input(mem: MemoryUnitInput) -> None:
    if mem.type not in ALLOWED_TYPES:
        raise ValidationError("invalid type", "type")
    if mem.modality not in ALLOWED_MODALITIES:
        raise ValidationError("invalid modality", "modality")
    if mem.provenance.source not in ALLOWED_PROVENANCE_SOURCES:
        raise ValidationError("invalid provenance.source", "provenance.source")
    if mem.embedding.dimension != 768:
        raise ValidationError("embedding.dimension must be 768", "embedding.dimension")
    if len(mem.embedding.vector) != 768:
        raise ValidationError("embedding.vector must have length 768", "embedding.vector")
    if mem.provenance.confidence < 0.0 or mem.provenance.confidence > 1.0:
        raise ValidationError("provenance.confidence must be in [0.0, 1.0]", "provenance.confidence")
    if mem.temporal.updated_at is not None:
        raise ValidationError("temporal.updated_at must be null for input", "temporal.updated_at")
    if mem.tombstoned is not False:
        raise ValidationError("tombstoned must be false for input", "tombstoned")


def validate_query_spec(spec: QuerySpec) -> QuerySpec:
    if spec.query_text.strip() == "":
        raise ValidationError("query_text must not be empty", "query_text")
    if spec.order not in ALLOWED_ORDER:
        raise ValidationError("invalid order", "order")
    filters = spec.filters
    if filters and filters.min_confidence is not None:
        if filters.min_confidence < 0.0 or filters.min_confidence > 1.0:
            raise ValidationError("min_confidence must be in [0.0, 1.0]", "filters.min_confidence")
    normalized_filters = normalize_filters(filters)
    return QuerySpec(
        query_text=spec.query_text,
        top_k=spec.top_k,
        cursor=spec.cursor,
        order=spec.order,
        include_tombstoned=spec.include_tombstoned,
        filters=normalized_filters,
    )


def normalize_filters(filters: Filters | None) -> Filters | None:
    if filters is None:
        return None
    return Filters(
        modality=_copy_list(filters.modality),
        type=_copy_list(filters.type),
        domain=_copy_list(filters.domain),
        tags_any=normalize_tags(filters.tags_any),
        tags_all=normalize_tags(filters.tags_all),
        provenance_source=_copy_list(filters.provenance_source),
        min_confidence=filters.min_confidence,
        time_range=filters.time_range,
    )


def _copy_list(values: Iterable[str] | None) -> list[str] | None:
    if values is None:
        return None
    return list(values)
