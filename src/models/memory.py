from __future__ import annotations

import msgspec


class Content(msgspec.Struct):
    raw: str
    normalized: str | None = None


class Embedding(msgspec.Struct):
    vector: list[float]
    model: str
    dimension: int


class Metadata(msgspec.Struct):
    domain: str | None = None
    tags: list[str] | None = None
    related_ids: list[str] | None = None


class Provenance(msgspec.Struct):
    source: str
    confidence: float
    actor_id: str | None = None
    rationale: str | None = None


class Temporal(msgspec.Struct):
    created_at: str
    updated_at: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None


class TemporalInput(msgspec.Struct):
    updated_at: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None


class MemoryUnit(msgspec.Struct):
    id: str
    type: str
    modality: str
    content: Content
    embedding: Embedding
    provenance: Provenance
    temporal: Temporal
    version: int
    tombstoned: bool
    metadata: Metadata | None = None


class MemoryUnitInput(msgspec.Struct):
    type: str
    modality: str
    content: Content
    embedding: Embedding
    provenance: Provenance
    temporal: TemporalInput
    tombstoned: bool
    metadata: Metadata | None = None
