# BlueWirks Atlas — v0.1 Frozen Spec

**Status:** Frozen v0.1 (contracts must not change without an explicit migration plan)  
**Updated:** 2026-02-04

This document is the in-repo contract for **BlueWirks Atlas**. It defines:

- The **frozen MemoryUnit schema** (fields, types, required/optional, constraints)
- The **Atlas storage API contract** (method names, inputs/outputs, errors)
- Target **language/runtime** + **expected project structure**
- Recommended **storage backend** + **allowed dependencies**
- **Query requirements** (filters, pagination, ordering, indexes)

---

## 0) Non-Negotiable Invariants

- **Atlas remembers; it does not reason.**
- **No hard deletes.** Deletion is represented by **tombstoning**.
- **No in-place overwrites.** Updates create a **new version**.
- **All writes require provenance** (`source` + `confidence`).
- **Embedding dimension is fixed at 768** for v0.1.

---

## 1) Frozen `MemoryUnit` Schema (v0.1)

A `MemoryUnit` is a single, versioned memory record with provenance.

### 1.1 Types

- `UUID`: RFC 4122 string form.
- `timestamp`: ISO-8601 UTC string (`YYYY-MM-DDTHH:MM:SSZ`) recommended.
- `blob_ref`: local filesystem reference (string path or content-addressed key).

### 1.2 Enumerations

- `type`: `observation` | `analysis` | `decision` | `artifact` | `annotation`
- `modality`: `text` | `code` | `audio` | `image` | `structured`
- `provenance.source`: `human` | `scribe` | `system`

### 1.3 Versioning Semantics (clarified)

- `id` is the **logical identity** across versions.
- `version` is the **monotonic version number** for that logical identity.
- Storage must allow multiple rows per logical `id`.

> **SQLite storage key:** `PRIMARY KEY (id, version)`

### 1.4 Schema (fields)

| Field | Type | Required | Constraints / Notes |
|---|---:|:---:|---|
| `id` | UUID | ✅ | Logical identity across versions (not unique per row by itself) |
| `type` | enum | ✅ | See enumerations |
| `modality` | enum | ✅ | See enumerations |
| `content.raw` | string \| blob_ref | ✅ | Raw payload or reference to local blob |
| `content.normalized` | string | ⛔ | Canonical text (recommended for search) |
| `embedding.vector` | float[768] | ✅ | **Must be 768 dims** |
| `embedding.model` | string | ✅ | e.g., `BAAI/bge-base-en-v1.5` |
| `embedding.dimension` | int | ✅ | **Must be 768** |
| `metadata.domain` | string | ⛔ | e.g., `forge` \| `scribe` \| `external` |
| `metadata.tags` | string[] | ⛔ | Case-normalized |
| `metadata.related_ids` | UUID[] | ⛔ | Links should normally reference a logical `id` (not a specific version) |
| `provenance.source` | enum | ✅ | See enumerations |
| `provenance.actor_id` | string | ⛔ | Optional user/agent identifier |
| `provenance.confidence` | float | ✅ | 0.0–1.0 |
| `provenance.rationale` | string | ⛔ | Keep concise |
| `temporal.created_at` | timestamp | ✅ | Set on insert; immutable per version |
| `temporal.updated_at` | timestamp | ⛔ | When this version was superseded (optional) |
| `temporal.valid_from` | timestamp | ⛔ | Optional |
| `temporal.valid_to` | timestamp | ⛔ | Optional |
| `version` | int | ✅ | `>= 1`; increments per logical `id` |
| `tombstoned` | bool | ✅ | Default `false` |

### 1.5 Schema Constraints (must enforce)

1. **Provenance required:** `provenance.source` and `provenance.confidence` must be present.
2. **Embedding fixed:** `embedding.dimension == 768` and `len(embedding.vector) == 768`.
3. **Append-first versioning:** Updates must create a new row/version and increment `version`.
4. **No deletes:** Tombstone only (`tombstoned = true`).
5. **Time:** `temporal.created_at` is required and immutable per version.

---

## 2) Atlas v0.1 Storage API Contract

Atlas is a **local library interface** (not a network service). Forge calls Atlas through this contract.

### 2.1 Configuration (clarified)

Atlas must be initialized with an **Embedder** implementation used for query embeddings:

- `embed(text: str) -> float[768]`

> Atlas computes query embeddings locally. Writes provide embeddings; queries embed `query_text` internally.

### 2.2 Input Types

#### `MemoryUnitInput`
`MemoryUnitInput` is a `MemoryUnit` **without**:
- `id` (Atlas/Forge assigns)
- `temporal.created_at` (Atlas/Forge assigns)
- `version` (Atlas assigns)

#### `QuerySpec` (v0.1)
```json
{
  "query_text": "string (required)",
  "top_k": 20,
  "cursor": "opaque string (optional)",
  "order": "relevance | recency",
  "include_tombstoned": false,
  "filters": {
    "modality": ["text", "code"],
    "type": ["analysis"],
    "domain": ["scribe"],
    "tags_any": ["bluewirks", "atlas"],
    "tags_all": ["atlas"],
    "provenance_source": ["human", "scribe"],
    "min_confidence": 0.6,
    "time_range": ["2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z"]
  }
}
```

### 2.3 Methods

#### `write_memory(input: MemoryUnitInput, for_id: UUID | null = null) -> { id: UUID, version: int }`
- If `for_id == null`: creates a new logical memory (`id=new`, `version=1`).
- If `for_id != null`: creates a new version for that logical id (`id=for_id`, `version=next`).
- Validates schema + constraints.

**Errors:** `ValidationError` | `PermissionError` | `InternalError`

---

#### `get_memory(id: UUID, version: int | null = null) -> MemoryUnit`
- If `version == null`: returns the latest non-tombstoned version.
- If `version != null`: returns that specific version.

**Errors:** `NotFound` | `PermissionError` | `InternalError`

---

#### `query_memory(spec: QuerySpec) -> { results: MemoryUnit[], next_cursor?: string }`
- Computes query embedding via the configured Embedder.
- Performs semantic retrieval (vector similarity).
- Applies filters, ordering, cursor pagination.

**Errors:** `ValidationError` | `PermissionError` | `InternalError`

---

#### `tombstone_memory(id: UUID, reason: string) -> { success: true }`
- Tombstones the logical memory (all versions are excluded unless `include_tombstoned=true`).
- Stores the reason in an append-only audit table (`audit_tombstones`).

**Errors:** `NotFound` | `PermissionError` | `InternalError`

---

### 2.4 Error Contracts (v0.1)

All errors should be JSON-serializable and include a stable `code`.

- `ValidationError`: `code`, `message`, `field_path?`
- `PermissionError`: `code`, `message`
- `NotFound`: `code`, `message`, `id`
- `InternalError`: `code`, `message`, `cause?`

---

## 3) Target Language/Runtime + Expected Project Structure

### 3.1 Target
**Python 3.11+** (local-only).

Rationale:
- Built-in SQLite support
- Fast iteration loop
- Strong ecosystem for vector math

### 3.2 Expected project layout
```txt
bluewirks-atlas/
├── src/
│   ├── atlas/        # public API (write/query/get/tombstone)
│   ├── models/       # schema + validation
│   ├── storage/      # sqlite adapter + migrations
│   ├── index/        # vector + fts + rerank utilities
│   └── audit/        # append-only audit helpers
├── tests/
├── docs/
└── .codex/
```

---

## 4) Storage Backend + Allowed Dependencies

### 4.1 Recommended backend (v0.1)
**SQLite** (embedded DB). Enable **WAL mode** for improved concurrency/performance.

### 4.2 Storage tables (suggested)

- `memory_units(id TEXT, version INTEGER, ... , PRIMARY KEY(id, version))`
- `audit_tombstones(id TEXT PRIMARY KEY, tombstoned_at TEXT, reason TEXT, actor_id TEXT NULL)`
- `memory_units_fts` (FTS5 virtual table over `content.normalized`) with external-content linkage
- Optional: `tags(memory_id TEXT, tag TEXT, PRIMARY KEY(memory_id, tag))`

### 4.3 Vector storage
- Store `embedding.vector` as packed `float32` **BLOB**
- Store `embedding.model` and `embedding.dimension` in columns
- Optional: behind a feature flag, allow a SQLite vector extension later

### 4.4 Blob storage
- Store large binary payloads (audio/images) as files
- `content.raw` contains a `blob_ref` (path or content-addressed key)
- Atlas stores metadata + embedding + provenance in SQLite

### 4.5 Allowed dependencies (v0.1)
- Python standard library (`sqlite3`, `json`, `uuid`, `datetime`, `hashlib`, `pathlib`)
- `numpy` (vector math / serialization)
- Optional (strict validation): `pydantic` **or** `msgspec`

**Not allowed in v0.1:**
- ORMs (keep SQL explicit)
- Network clients
- Background autonomy frameworks

---

## 5) Query Requirements

### 5.1 Filters
Atlas must support:
- `modality[]`
- `type[]`
- `domain[]`
- `tags_any[]` and `tags_all[]`
- `provenance_source[]`
- `min_confidence`
- `time_range [start, end]`
- `include_tombstoned` (default false)

### 5.2 Ordering
- `relevance` (default): vector similarity primary, then `temporal.created_at` as tie-breaker
- `recency`: `temporal.created_at DESC` (optionally with a semantic threshold)

### 5.3 Pagination
Cursor-based pagination:
- `cursor` is **opaque**
- cursor should encode enough to continue the ordered stream (e.g., last_score, last_created_at, last_id)

### 5.4 Indexes (SQLite)
Required indexes:
- `PRIMARY KEY(id, version)`
- `INDEX(id)` (fast latest lookup)
- `INDEX(temporal_created_at)` (recency and time_range)
- `INDEX(type, modality)`
- `INDEX(metadata_domain)`
- `INDEX(tombstoned)`
- `FTS5(content_normalized)` virtual table

Optional (if tags become heavy):
- `tags` join table with `INDEX(tag)` and `INDEX(memory_id)`

---

## 6) References (rationale / upstream docs)

- SQLite CREATE TABLE / composite primary keys: https://www.sqlite.org/lang_createtable.html
- SQLite WAL mode: https://sqlite.org/wal.html
- SQLite FTS5: https://www.sqlite.org/fts5.html
- SQLite JSON1: https://sqlite.org/json1.html
- BGE base embedding model card: https://huggingface.co/BAAI/bge-base-en-v1.5
