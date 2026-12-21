ALTER TABLE dw_memory_snapshots
    ADD COLUMN snapshot_version BIGINT NOT NULL DEFAULT 1
        CHECK (snapshot_version > 0);
ALTER TABLE dw_memory_snapshots
    ADD COLUMN previous_snapshot_id UUID;
ALTER TABLE dw_memory_snapshots
    ADD COLUMN tombstone_through_server_sequence BIGINT NOT NULL DEFAULT 0
        CHECK (tombstone_through_server_sequence >= 0);
ALTER TABLE dw_memory_snapshots
    ADD CONSTRAINT dw_memory_snapshots_identity_unique
        UNIQUE (snapshot_id, installation_id, owner_id);
ALTER TABLE dw_memory_snapshots
    ADD CONSTRAINT dw_memory_snapshots_previous_same_scope_fk
        FOREIGN KEY (previous_snapshot_id, installation_id, owner_id)
        REFERENCES dw_memory_snapshots(snapshot_id, installation_id, owner_id);
CREATE UNIQUE INDEX dw_memory_snapshots_install_version_idx
    ON dw_memory_snapshots(installation_id, snapshot_version);

CREATE TABLE dw_snapshot_heads (
    installation_id VARCHAR(96) PRIMARY KEY,
    owner_id VARCHAR(96) NOT NULL,
    snapshot_id UUID NOT NULL,
    snapshot_version BIGINT NOT NULL CHECK (snapshot_version > 0),
    covered_server_sequence BIGINT NOT NULL CHECK (covered_server_sequence >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (installation_id, owner_id)
        REFERENCES dw_installations(installation_id, owner_id),
    FOREIGN KEY (snapshot_id, installation_id, owner_id)
        REFERENCES dw_memory_snapshots(snapshot_id, installation_id, owner_id)
);

CREATE TABLE dw_memory_tombstones (
    tombstone_id UUID PRIMARY KEY,
    owner_id VARCHAR(96) NOT NULL,
    actor_installation_id VARCHAR(96) NOT NULL,
    through_server_sequence BIGINT NOT NULL CHECK (through_server_sequence > 0),
    reason_code VARCHAR(32) NOT NULL
        CHECK (reason_code IN ('owner_request', 'retention_policy', 'security_incident')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (actor_installation_id, owner_id)
        REFERENCES dw_installations(installation_id, owner_id),
    UNIQUE (owner_id, through_server_sequence)
);
CREATE INDEX dw_memory_tombstones_owner_cutoff_idx
    ON dw_memory_tombstones(owner_id, through_server_sequence DESC);

DROP TRIGGER IF EXISTS dw_memory_tombstones_immutable ON dw_memory_tombstones;
CREATE TRIGGER dw_memory_tombstones_immutable
    BEFORE UPDATE OR DELETE ON dw_memory_tombstones
    FOR EACH ROW EXECUTE FUNCTION dw_reject_immutable_row_mutation();
