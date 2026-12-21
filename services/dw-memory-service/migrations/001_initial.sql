CREATE TABLE IF NOT EXISTS dw_installations (
    installation_id VARCHAR(96) PRIMARY KEY
        CHECK (installation_id ~ '^[A-Za-z0-9_-]{1,96}$'),
    owner_id VARCHAR(96) NOT NULL
        CHECK (owner_id ~ '^[A-Za-z0-9_-]{1,96}$'),
    token_sha256 CHAR(64) NOT NULL UNIQUE
        CHECK (token_sha256 ~ '^[0-9a-f]{64}$'),
    status TEXT NOT NULL CHECK (status IN ('active', 'revoked')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    UNIQUE (installation_id, owner_id),
    CHECK ((status = 'active' AND revoked_at IS NULL) OR (status = 'revoked' AND revoked_at IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS dw_gateway_nonces (
    installation_id VARCHAR(96) NOT NULL REFERENCES dw_installations(installation_id),
    nonce UUID NOT NULL,
    gateway_key_id VARCHAR(32) NOT NULL
        CHECK (gateway_key_id ~ '^[A-Za-z0-9._-]{1,32}$'),
    issued_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (installation_id, nonce),
    CHECK (expires_at > issued_at)
);
CREATE INDEX IF NOT EXISTS dw_gateway_nonces_expiry_idx ON dw_gateway_nonces(expires_at);

CREATE TABLE IF NOT EXISTS dw_memory_events (
    server_sequence BIGSERIAL PRIMARY KEY,
    event_id UUID NOT NULL UNIQUE,
    owner_id VARCHAR(96) NOT NULL,
    installation_id VARCHAR(96) NOT NULL,
    local_sequence BIGINT NOT NULL CHECK (local_sequence > 0),
    event_type VARCHAR(32) NOT NULL
        CHECK (event_type IN ('engineering_task', 'validation_result', 'phase_acceptance', 'decision')),
    schema_version SMALLINT NOT NULL CHECK (schema_version > 0),
    payload_ciphertext BYTEA NOT NULL CHECK (octet_length(payload_ciphertext) > 0),
    payload_nonce BYTEA NOT NULL CHECK (octet_length(payload_nonce) = 12),
    encryption_key_id VARCHAR(32) NOT NULL
        CHECK (encryption_key_id ~ '^[A-Za-z0-9._-]{1,32}$'),
    payload_digest CHAR(64) NOT NULL CHECK (payload_digest ~ '^[0-9a-f]{64}$'),
    client_event_digest CHAR(64) NOT NULL CHECK (client_event_digest ~ '^[0-9a-f]{64}$'),
    previous_event_digest CHAR(64) NOT NULL CHECK (previous_event_digest ~ '^[0-9a-f]{64}$'),
    event_digest CHAR(64) NOT NULL CHECK (event_digest ~ '^[0-9a-f]{64}$'),
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (installation_id, local_sequence),
    FOREIGN KEY (installation_id, owner_id)
        REFERENCES dw_installations(installation_id, owner_id)
);
CREATE INDEX IF NOT EXISTS dw_memory_events_owner_cursor_idx
    ON dw_memory_events(owner_id, server_sequence);
CREATE INDEX IF NOT EXISTS dw_memory_events_installation_sequence_idx
    ON dw_memory_events(installation_id, local_sequence);

CREATE TABLE IF NOT EXISTS dw_memory_snapshots (
    snapshot_id UUID PRIMARY KEY,
    owner_id VARCHAR(96) NOT NULL,
    installation_id VARCHAR(96) NOT NULL,
    schema_version SMALLINT NOT NULL CHECK (schema_version > 0),
    covered_server_sequence BIGINT NOT NULL CHECK (covered_server_sequence >= 0),
    payload_ciphertext BYTEA NOT NULL CHECK (octet_length(payload_ciphertext) > 0),
    payload_nonce BYTEA NOT NULL CHECK (octet_length(payload_nonce) = 12),
    encryption_key_id VARCHAR(32) NOT NULL
        CHECK (encryption_key_id ~ '^[A-Za-z0-9._-]{1,32}$'),
    payload_digest CHAR(64) NOT NULL CHECK (payload_digest ~ '^[0-9a-f]{64}$'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (installation_id, covered_server_sequence, payload_digest),
    FOREIGN KEY (installation_id, owner_id)
        REFERENCES dw_installations(installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_sync_cursors (
    installation_id VARCHAR(96) PRIMARY KEY,
    owner_id VARCHAR(96) NOT NULL,
    last_accepted_local_sequence BIGINT NOT NULL DEFAULT 0
        CHECK (last_accepted_local_sequence >= 0),
    last_delivered_server_sequence BIGINT NOT NULL DEFAULT 0
        CHECK (last_delivered_server_sequence >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    FOREIGN KEY (installation_id, owner_id)
        REFERENCES dw_installations(installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_integrity_checkpoints (
    checkpoint_id BIGSERIAL PRIMARY KEY,
    owner_id VARCHAR(96) NOT NULL,
    installation_id VARCHAR(96) NOT NULL,
    first_server_sequence BIGINT NOT NULL CHECK (first_server_sequence > 0),
    last_server_sequence BIGINT NOT NULL CHECK (last_server_sequence >= first_server_sequence),
    chain_digest CHAR(64) NOT NULL CHECK (chain_digest ~ '^[0-9a-f]{64}$'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (installation_id, last_server_sequence),
    FOREIGN KEY (installation_id, owner_id)
        REFERENCES dw_installations(installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_security_audit (
    audit_id BIGSERIAL PRIMARY KEY,
    installation_id VARCHAR(96),
    action VARCHAR(64) NOT NULL,
    outcome VARCHAR(32) NOT NULL,
    http_status SMALLINT,
    request_id UUID,
    gateway_key_id VARCHAR(32),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS dw_security_audit_created_idx
    ON dw_security_audit(created_at);

CREATE OR REPLACE FUNCTION dw_reject_immutable_row_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'DW memory records are append-only';
    RETURN OLD;
END;
$$;

DROP TRIGGER IF EXISTS dw_memory_events_immutable ON dw_memory_events;
CREATE TRIGGER dw_memory_events_immutable
    BEFORE UPDATE OR DELETE ON dw_memory_events
    FOR EACH ROW EXECUTE FUNCTION dw_reject_immutable_row_mutation();

DROP TRIGGER IF EXISTS dw_memory_snapshots_immutable ON dw_memory_snapshots;
CREATE TRIGGER dw_memory_snapshots_immutable
    BEFORE UPDATE OR DELETE ON dw_memory_snapshots
    FOR EACH ROW EXECUTE FUNCTION dw_reject_immutable_row_mutation();

DROP TRIGGER IF EXISTS dw_integrity_checkpoints_immutable ON dw_integrity_checkpoints;
CREATE TRIGGER dw_integrity_checkpoints_immutable
    BEFORE UPDATE OR DELETE ON dw_integrity_checkpoints
    FOR EACH ROW EXECUTE FUNCTION dw_reject_immutable_row_mutation();

DROP TRIGGER IF EXISTS dw_security_audit_immutable ON dw_security_audit;
CREATE TRIGGER dw_security_audit_immutable
    BEFORE UPDATE OR DELETE ON dw_security_audit
    FOR EACH ROW EXECUTE FUNCTION dw_reject_immutable_row_mutation();
