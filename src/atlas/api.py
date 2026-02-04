from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import sqlite3
import uuid
from typing import Protocol

from atlas.errors import InternalError, NotFound, ValidationError
from audit.tombstones import insert_tombstone, is_tombstoned
from index.candidates import select_candidates
from index.cursor import apply_cursor, build_next_cursor, validate_cursor
from index.similarity import rank_candidates
from models.memory import (
    Content,
    Embedding,
    MemoryUnit,
    MemoryUnitInput,
    Metadata,
    Provenance,
    Temporal,
)
from models.query import QuerySpec
from models.validation import (
    normalize_tags,
    parse_memory_input,
    parse_query_spec,
    validate_memory_input,
    validate_query_spec,
)
from storage.serialization import pack_embedding, unpack_embedding
from storage.sqlite import init_db, open_connection
from storage.tags import fetch_tags, insert_tags


@dataclass(frozen=True)
class AtlasConfig:
    db_path: str


class Embedder(Protocol):
    def embed(self, text: str) -> list[float]:
        ...


class Atlas:
    def __init__(self, config: AtlasConfig, embedder: Embedder) -> None:
        self._conn = open_connection(config.db_path)
        init_db(self._conn)
        self._embedder = embedder

    def write_memory(self, input: MemoryUnitInput, for_id: str | None = None) -> dict:
        try:
            mem = parse_memory_input(input)
            validate_memory_input(mem)
            if for_id is not None and is_tombstoned(self._conn, for_id):
                raise ValidationError("cannot write to tombstoned id", "id")
            if for_id is None:
                memory_id = str(uuid.uuid4())
                version = 1
                previous_version = None
            else:
                memory_id = for_id
                previous_version = self._get_latest_version(for_id)
                if previous_version is None:
                    raise NotFound("memory id not found", for_id)
                version = previous_version + 1
            created_at = _utc_now()
            tags = normalize_tags(mem.metadata.tags) if mem.metadata else None
            related_ids = mem.metadata.related_ids if mem.metadata else None
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO memory_units(
                        id, version, type, modality,
                        content_raw, content_normalized,
                        embedding, embedding_model, embedding_dimension,
                        metadata_domain, metadata_related_ids,
                        provenance_source, provenance_actor_id, provenance_confidence, provenance_rationale,
                        temporal_created_at, temporal_updated_at, temporal_valid_from, temporal_valid_to,
                        tombstoned
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        memory_id,
                        version,
                        mem.type,
                        mem.modality,
                        mem.content.raw,
                        mem.content.normalized,
                        pack_embedding(mem.embedding.vector),
                        mem.embedding.model,
                        mem.embedding.dimension,
                        mem.metadata.domain if mem.metadata else None,
                        json.dumps(related_ids) if related_ids is not None else None,
                        mem.provenance.source,
                        mem.provenance.actor_id,
                        mem.provenance.confidence,
                        mem.provenance.rationale,
                        created_at,
                        None,
                        mem.temporal.valid_from,
                        mem.temporal.valid_to,
                        0,
                    ),
                )
                insert_tags(self._conn, memory_id, version, tags)
                if previous_version is not None:
                    self._conn.execute(
                        """
                        UPDATE memory_units
                        SET temporal_updated_at = ?
                        WHERE id = ? AND version = ? AND temporal_updated_at IS NULL
                        """,
                        (created_at, memory_id, previous_version),
                    )
            return {"id": memory_id, "version": version}
        except (ValidationError, NotFound) as exc:
            raise exc
        except Exception as exc:  # noqa: BLE001
            raise InternalError("internal error", str(exc)) from exc

    def get_memory(self, id: str, version: int | None = None) -> MemoryUnit:
        try:
            if is_tombstoned(self._conn, id):
                raise NotFound("memory id not found", id)
            row = self._fetch_memory_row(id, version)
            if row is None:
                raise NotFound("memory id not found", id)
            return self._row_to_memory_unit(row)
        except (ValidationError, NotFound) as exc:
            raise exc
        except Exception as exc:  # noqa: BLE001
            raise InternalError("internal error", str(exc)) from exc

    def query_memory(self, spec: QuerySpec) -> dict:
        try:
            parsed = parse_query_spec(spec)
            validated = validate_query_spec(parsed)
            query_vector = self._embedder.embed(validated.query_text)
            if len(query_vector) != 768:
                raise InternalError("embedder returned invalid vector", "invalid embedding length")
            prefilter_min = max(validated.top_k, 0)
            fallback_cap = max(prefilter_min * 5, prefilter_min)
            candidates = select_candidates(
                self._conn,
                validated.query_text,
                validated.filters,
                validated.include_tombstoned,
                prefilter_min=prefilter_min,
                fallback_cap=fallback_cap,
            )
            ranked = rank_candidates(candidates, query_vector, validated.order)
            if validated.cursor:
                payload = validate_cursor(validated.cursor, validated)
                ranked = apply_cursor(ranked, validated.order, payload)
            page_size = max(validated.top_k, 0)
            page = ranked[:page_size] if page_size else []
            results = [self._row_to_memory_unit(row) for row, _score in page]
            response: dict = {"results": results}
            if page_size and len(ranked) > page_size:
                last_row, last_score = page[-1]
                response["next_cursor"] = build_next_cursor(validated, last_row, last_score)
            return response
        except (ValidationError, NotFound) as exc:
            raise exc
        except Exception as exc:  # noqa: BLE001
            raise InternalError("internal error", str(exc)) from exc

    def tombstone_memory(self, id: str, reason: str) -> dict:
        try:
            if self._get_latest_version(id) is None:
                raise NotFound("memory id not found", id)
            if is_tombstoned(self._conn, id):
                return {"success": True}
            with self._conn:
                insert_tombstone(self._conn, id, reason, None)
            return {"success": True}
        except (ValidationError, NotFound) as exc:
            raise exc
        except Exception as exc:  # noqa: BLE001
            raise InternalError("internal error", str(exc)) from exc

    def close(self) -> None:
        self._conn.close()

    def _get_latest_version(self, memory_id: str) -> int | None:
        cursor = self._conn.execute(
            "SELECT MAX(version) AS max_version FROM memory_units WHERE id = ?",
            (memory_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return row["max_version"]

    def _fetch_memory_row(self, memory_id: str, version: int | None) -> sqlite3.Row | None:
        if version is None:
            cursor = self._conn.execute(
                "SELECT * FROM memory_units WHERE id = ? ORDER BY version DESC LIMIT 1",
                (memory_id,),
            )
        else:
            cursor = self._conn.execute(
                "SELECT * FROM memory_units WHERE id = ? AND version = ? LIMIT 1",
                (memory_id, version),
            )
        return cursor.fetchone()

    def _row_to_memory_unit(self, row: sqlite3.Row) -> MemoryUnit:
        tags = fetch_tags(self._conn, row["id"], row["version"])
        related_ids = None
        if row["metadata_related_ids"]:
            related_ids = json.loads(row["metadata_related_ids"])
        metadata = None
        if row["metadata_domain"] is not None or related_ids is not None or tags:
            metadata = Metadata(
                domain=row["metadata_domain"],
                tags=tags or None,
                related_ids=related_ids,
            )
        return MemoryUnit(
            id=row["id"],
            type=row["type"],
            modality=row["modality"],
            content=Content(
                raw=row["content_raw"],
                normalized=row["content_normalized"],
            ),
            embedding=Embedding(
                vector=unpack_embedding(row["embedding"]),
                model=row["embedding_model"],
                dimension=row["embedding_dimension"],
            ),
            metadata=metadata,
            provenance=Provenance(
                source=row["provenance_source"],
                actor_id=row["provenance_actor_id"],
                confidence=row["provenance_confidence"],
                rationale=row["provenance_rationale"],
            ),
            temporal=Temporal(
                created_at=row["temporal_created_at"],
                updated_at=row["temporal_updated_at"],
                valid_from=row["temporal_valid_from"],
                valid_to=row["temporal_valid_to"],
            ),
            version=row["version"],
            tombstoned=bool(row["tombstoned"]),
        )


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
