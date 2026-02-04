# BlueWirks Atlas v0.1 — Implementation Plan

## Summary
Build a minimal, explicit Python 3.11+ library that implements the frozen Atlas v0.1 API using SQLite (WAL), msgspec parsing plus manual invariant checks, FTS5 prefiltering with a controlled fallback scan, cosine similarity ranking, cursor pagination with query hash validation, and tombstone auditing in audit_tombstones only.

No extra features.  
No global state.  
No network or async.  
No in-place updates except the single mandated `temporal_updated_at` write on supersession.

---

## Public API (Frozen)

### Classes
- Atlas
- AtlasConfig
- Embedder (Protocol)

### Methods
- write_memory(input: MemoryUnitInput, for_id: str | None = None) -> {id, version}
- get_memory(id: str, version: int | None = None) -> MemoryUnit
- query_memory(spec: QuerySpec) -> {results, next_cursor?}
- tombstone_memory(id: str, reason: str) -> {success: True}
- close()

### Errors (JSON-serializable)
- ValidationError
- PermissionError (reserved, not raised in v0.1)
- NotFound
- InternalError

---

## Build Order (Follow Exactly)

1. storage  
2. serialization  
3. models  
4. validation  
5. audit  
6. tags  
7. candidate selection  
8. similarity & ranking  
9. cursor pagination  
10. public API facade  
11. tests  

---

## Implementation Details By Module

### storage
- Copy `schema.sql` verbatim (no edits)
- open_connection(db_path) with WAL + foreign_keys ON
- init_db(conn) executes schema.sql as a single script
- No global connection

### serialization
- pack_embedding(vector) → float32 bytes
- unpack_embedding(blob) → list[float]

### models
- msgspec structs only (strict parsing)
- MemoryUnitInput, MemoryUnit, QuerySpec, Filters
- No business logic

### validation
- Manual invariant checks:
  - enums
  - embedding dimension == 768
  - provenance required
  - confidence ∈ [0.0, 1.0]
  - reject empty query_text
  - reject writes to tombstoned IDs

### audit
- Tombstones recorded ONLY in audit_tombstones
- No mutation of memory_units

### tags
- Join table
- Lowercase, trimmed
- Version-scoped

### candidate selection
- FTS5 prefilter is primary
- Apply filters in SQL
- Exclude tombstoned IDs
- Controlled fallback scan if FTS < prefilter_min
- Fallback capped by fallback_cap

### similarity & ranking
- Cosine similarity
- Deterministic ordering

### cursor pagination
- Base64 JSON cursor
- Includes query hash + ordering keys
- Reject mismatched cursor reuse

### public API facade
- Class-based Atlas
- Enforces all validation
- No extra behavior

### tests
- Black-box via public API
- Deterministic
- Enforces invariants

---

## Explicit Assumptions

- AtlasConfig contains only db_path
- Embedder injected at init
- Tombstoning never creates a MemoryUnit
- Only allowed in-place update is temporal_updated_at on supersession
- PermissionError reserved for future use
- content.raw stored as TEXT without filesystem validation

---

## Final Rule

If implementation behavior and this document disagree, **this document wins**.
