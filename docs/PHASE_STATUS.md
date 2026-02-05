# Atlas Phase Status

## Phase 1 — Query Semantics & Ranking

**Status:** COMPLETE  
**Version:** v1  
**Frozen:** Yes

### Scope frozen
- QuerySpec validation
- Deterministic ordering and tie-break rules
- Cursor encoding, validation, and replay
- Tombstone inclusion/exclusion semantics
- Latest-only query behavior
- FTS prefilter and fallback scan behavior
- Deterministic ranking boosts (opt-in)
- Query debug explainability (opt-in)

### Change policy
From this point forward, **any change to query behavior MUST**:
1. Update `docs/atlas_query_contract_v1.md`
2. Update or add tests in `tests/test_query_contract_v1.py`

Consumers (agents, Scribe, tools, integrations) may rely on Atlas query behavior as stable.

## Phase 2 — Multi-Repo & Workspace Semantics

**Status:** COMPLETE  
**Version:** v1  
**Frozen:** Yes

### Scope frozen
- `repo_scope.include` / `repo_scope.exclude` semantics
- Default cross-repo query behavior
- Repo-local tombstone guarantees
- Cursor isolation across repo scopes
- Deterministic ordering under repo scoping
- Handling of unknown / NULL repo_id rows

### Change policy
From this point forward, **any change to workspace or repo scoping behavior MUST**:
1. Update `docs/atlas_workspace_contract_v1.md`
2. Update or add tests in `tests/test_workspace_semantics_v1.py`

Consumers (agents, tools, integrations) may rely on Phase 2 behavior as stable.

## Phase 3 — Agent Read-Only Consumption

**Status:** COMPLETE  
**Version:** v1  
**Frozen:** Yes

### Scope frozen
- Agent read-only access (`query_memory`, `get_memory`, cursor pagination)
- Deterministic query replay and ordering stability
- Repo scope enforcement in agent queries
- Debug passthrough semantics (informational only)
- Failure semantics for ValidationError / NotFound / InternalError

### Change policy
From this point forward, **any change to agent consumption behavior MUST**:
1. Update `docs/atlas_agent_contract_v1.md`
2. Update or add tests in `tests/test_agent_contract_v1.py`

Consumers (agents, tools, integrations) may rely on Phase 3 behavior as stable.

## Phase 4 — Evidence Assembly

**Status:** COMPLETE  
**Version:** v1  
**Frozen:** Yes

### Scope frozen
- EvidenceBundle structure and fields
- EvidenceHit structure and grounding requirements
- Strict grounding parsing (malformed grounding excluded)
- Deterministic ordering (matches Atlas query order)
- Cursor passthrough and exhausted semantics
- Deterministic, bounded confidence calculation
- Read-only evidence assembly (no reasoning, no inference)

### Explicit non-goals
The following are **explicitly out of scope** for Phase 4:
- Reasoning or summarization
- Ranking changes
- Heuristic reordering
- Token budgeting
- Learning or feedback loops

### Change policy
From this point forward, **any change to evidence assembly MUST**:
1. Update `docs/atlas_evidence_contract_v1.md`
2. Update or add tests in `tests/test_evidence_assembly_v1.py`

All reasoning and planning logic must live **outside Atlas** and operate only on EvidenceBundles.
