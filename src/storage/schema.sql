-- BlueWirks Atlas v0.1 Schema
-- Frozen, append-only, SQLite

-- =====================
-- Pragmas
-- =====================
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA synchronous = NORMAL;

-- =====================
-- Core memory table
-- =====================
CREATE TABLE IF NOT EXISTS memory_units (
    id TEXT NOT NULL,
    version INTEGER NOT NULL,

    type TEXT NOT NULL,
    modality TEXT NOT NULL,

    content_raw TEXT NOT NULL,
    content_normalized TEXT,

    embedding BLOB NOT NULL,
    embedding_model TEXT NOT NULL,
    embedding_dimension INTEGER NOT NULL CHECK (embedding_dimension = 768),

    metadata_domain TEXT,
    metadata_related_ids TEXT,

    provenance_source TEXT NOT NULL,
    provenance_actor_id TEXT,
    provenance_confidence REAL NOT NULL CHECK (
        provenance_confidence >= 0.0 AND provenance_confidence <= 1.0
    ),
    provenance_rationale TEXT,

    temporal_created_at TEXT NOT NULL,
    temporal_updated_at TEXT,

    temporal_valid_from TEXT,
    temporal_valid_to TEXT,

    tombstoned INTEGER NOT NULL DEFAULT 0 CHECK (tombstoned IN (0,1)),

    PRIMARY KEY (id, version)
);

CREATE INDEX IF NOT EXISTS idx_memory_units_id
    ON memory_units(id);

CREATE INDEX IF NOT EXISTS idx_memory_units_created_at
    ON memory_units(temporal_created_at);

CREATE INDEX IF NOT EXISTS idx_memory_units_type_modality
    ON memory_units(type, modality);

CREATE INDEX IF NOT EXISTS idx_memory_units_domain
    ON memory_units(metadata_domain);

CREATE INDEX IF NOT EXISTS idx_memory_units_tombstoned
    ON memory_units(tombstoned);

CREATE INDEX IF NOT EXISTS idx_memory_units_latest
    ON memory_units(id)
    WHERE temporal_updated_at IS NULL;

-- =====================
-- Tags join table
-- =====================
CREATE TABLE IF NOT EXISTS memory_tags (
    memory_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    tag TEXT NOT NULL,

    PRIMARY KEY (memory_id, version, tag),

    FOREIGN KEY (memory_id, version)
        REFERENCES memory_units(id, version)
        ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_memory_tags_tag
    ON memory_tags(tag);

CREATE INDEX IF NOT EXISTS idx_memory_tags_memory
    ON memory_tags(memory_id, version);

-- =====================
-- Tombstone audit table
-- =====================
CREATE TABLE IF NOT EXISTS audit_tombstones (
    id TEXT NOT NULL PRIMARY KEY,
    tombstoned_at TEXT NOT NULL,
    reason TEXT NOT NULL,
    actor_id TEXT
);

-- =====================
-- Full Text Search (FTS5)
-- =====================
CREATE VIRTUAL TABLE IF NOT EXISTS memory_units_fts
USING fts5(
    content_normalized,
    content='memory_units',
    content_rowid='rowid'
);

CREATE TRIGGER IF NOT EXISTS memory_units_ai
AFTER INSERT ON memory_units
BEGIN
    INSERT INTO memory_units_fts(rowid, content_normalized)
    VALUES (new.rowid, new.content_normalized);
END;

CREATE TRIGGER IF NOT EXISTS memory_units_ad
AFTER DELETE ON memory_units
BEGIN
    INSERT INTO memory_units_fts(memory_units_fts, rowid, content_normalized)
    VALUES ('delete', old.rowid, old.content_normalized);
END;

CREATE TRIGGER IF NOT EXISTS memory_units_au
AFTER UPDATE OF content_normalized ON memory_units
BEGIN
    INSERT INTO memory_units_fts(memory_units_fts, rowid, content_normalized)
    VALUES ('delete', old.rowid, old.content_normalized);

    INSERT INTO memory_units_fts(rowid, content_normalized)
    VALUES (new.rowid, new.content_normalized);
END;
