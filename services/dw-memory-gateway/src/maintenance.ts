import { canonicalJson } from "./contracts";
import { sha256Hex } from "./auth";
import {
  constantTimeEqual,
  decryptPayload,
  encryptPayload,
  serverEventDigest,
  type D1Database,
  type Keyring,
} from "./worker";

const ZERO_DIGEST = "0".repeat(64);
const encoder = new TextEncoder();

export class MaintenanceError extends Error {
  constructor(public status: number, public code: string) {
    super(code);
  }
}

interface ChainRow {
  server_sequence: number;
  local_sequence: number;
  event_type: string;
  schema_version: number;
  payload_digest: string;
  client_event_digest: string;
  previous_event_digest: string;
  event_digest: string;
}

interface ChainResult {
  event_count: number;
  first_server_sequence: number;
  last_server_sequence: number;
  chain_digest: string;
}

async function activeInstallation(db: D1Database, ownerId: string, installationId: string): Promise<void> {
  const row = await db.prepare(
    "SELECT status FROM dw_installations WHERE installation_id = ? AND owner_id = ?"
  ).bind(installationId, ownerId).first<{ status: string }>();
  if (!row || row.status !== "active") throw new MaintenanceError(403, "installation_scope_mismatch");
}

async function tombstoneCutoff(db: D1Database, ownerId: string): Promise<number> {
  const row = await db.prepare(
    "SELECT COALESCE(MAX(through_server_sequence), 0) AS cutoff FROM dw_memory_tombstones WHERE owner_id = ?"
  ).bind(ownerId).first<{ cutoff: number }>();
  return Number(row?.cutoff || 0);
}

export async function verifyEventChain(
  db: D1Database,
  input: { ownerId: string; installationId: string; throughServerSequence: number },
): Promise<ChainResult> {
  const { ownerId, installationId, throughServerSequence } = input;
  if (!Number.isSafeInteger(throughServerSequence) || throughServerSequence < 0) {
    throw new MaintenanceError(400, "invalid_integrity_cursor");
  }
  await activeInstallation(db, ownerId, installationId);
  const rows = await db.prepare(
    "SELECT server_sequence, local_sequence, event_type, schema_version, payload_digest, " +
    "client_event_digest, previous_event_digest, event_digest FROM dw_memory_events " +
    "WHERE owner_id = ? AND installation_id = ? AND server_sequence <= ? ORDER BY local_sequence ASC"
  ).bind(ownerId, installationId, throughServerSequence).all<ChainRow>();
  const events = rows.results || [];
  let expectedLocal = 1;
  let previous = ZERO_DIGEST;
  let first = 0;
  let last = 0;
  for (const row of events) {
    if (Number(row.local_sequence) !== expectedLocal) {
      throw new MaintenanceError(503, "event_chain_sequence_gap");
    }
    if (!constantTimeEqual(row.previous_event_digest, previous)) {
      throw new MaintenanceError(503, "event_chain_previous_digest_mismatch");
    }
    const digest = await serverEventDigest(
      row.client_event_digest,
      row.payload_digest,
      row.previous_event_digest,
      installationId,
      Number(row.local_sequence),
      row.event_type,
      Number(row.schema_version),
    );
    if (!constantTimeEqual(row.event_digest, digest)) {
      throw new MaintenanceError(503, "event_chain_digest_mismatch");
    }
    if (!first) first = Number(row.server_sequence);
    last = Number(row.server_sequence);
    previous = row.event_digest;
    expectedLocal += 1;
  }
  if (throughServerSequence > 0 && !events.length) {
    throw new MaintenanceError(409, "integrity_cursor_has_no_events");
  }
  if (throughServerSequence > 0 && last !== throughServerSequence) {
    throw new MaintenanceError(409, "integrity_cursor_not_on_installation_event");
  }
  return {
    event_count: events.length,
    first_server_sequence: first,
    last_server_sequence: last,
    chain_digest: previous,
  };
}

async function rangeDigest(
  db: D1Database,
  input: { ownerId: string; installationId: string; first: number; last: number },
): Promise<string> {
  const rows = await db.prepare(
    "SELECT server_sequence, local_sequence, event_digest FROM dw_memory_events " +
    "WHERE owner_id = ? AND installation_id = ? AND server_sequence BETWEEN ? AND ? ORDER BY local_sequence ASC"
  ).bind(input.ownerId, input.installationId, input.first, input.last).all<{
    server_sequence: number; local_sequence: number; event_digest: string;
  }>();
  const events = rows.results || [];
  if (!events.length || Number(events[0].server_sequence) !== input.first
    || Number(events[events.length - 1].server_sequence) !== input.last) {
    throw new MaintenanceError(409, "checkpoint_range_unavailable");
  }
  let expectedLocal = Number(events[0].local_sequence);
  for (const event of events) {
    if (Number(event.local_sequence) !== expectedLocal) throw new MaintenanceError(503, "checkpoint_sequence_gap");
    expectedLocal += 1;
  }
  return sha256Hex(encoder.encode(canonicalJson(events.map((event) => event.event_digest))));
}

export async function createIntegrityCheckpoint(
  db: D1Database,
  input: { ownerId: string; installationId: string; firstServerSequence: number; lastServerSequence: number },
): Promise<{ checkpoint_id: number; first_server_sequence: number; last_server_sequence: number; chain_digest: string }> {
  const { ownerId, installationId, firstServerSequence, lastServerSequence } = input;
  if (!Number.isSafeInteger(firstServerSequence) || !Number.isSafeInteger(lastServerSequence)
    || firstServerSequence < 1 || lastServerSequence < firstServerSequence) {
    throw new MaintenanceError(400, "invalid_checkpoint_range");
  }
  await verifyEventChain(db, { ownerId, installationId, throughServerSequence: lastServerSequence });
  const digest = await rangeDigest(db, {
    ownerId, installationId, first: firstServerSequence, last: lastServerSequence,
  });
  const results = await db.batch([
    db.prepare(
      "INSERT INTO dw_integrity_checkpoints (owner_id, installation_id, first_server_sequence, last_server_sequence, chain_digest) " +
      "VALUES (?, ?, ?, ?, ?) ON CONFLICT(installation_id, last_server_sequence) DO NOTHING RETURNING checkpoint_id"
    ).bind(ownerId, installationId, firstServerSequence, lastServerSequence, digest),
    db.prepare(
      "INSERT INTO dw_security_audit (installation_id, action, outcome, http_status) " +
      "SELECT ?, 'integrity_checkpoint', 'created', 201 WHERE changes() = 1"
    ).bind(installationId),
  ]);
  const inserted = results[0]?.results?.[0] as { checkpoint_id?: number } | undefined;
  if (inserted && typeof inserted.checkpoint_id === "number") {
    return {
      checkpoint_id: inserted.checkpoint_id,
      first_server_sequence: firstServerSequence,
      last_server_sequence: lastServerSequence,
      chain_digest: digest,
    };
  }
  const existing = await db.prepare(
    "SELECT checkpoint_id, owner_id, first_server_sequence, chain_digest FROM dw_integrity_checkpoints " +
    "WHERE installation_id = ? AND last_server_sequence = ?"
  ).bind(installationId, lastServerSequence).first<{
    checkpoint_id: number; owner_id: string; first_server_sequence: number; chain_digest: string;
  }>();
  if (!existing || existing.owner_id !== ownerId || Number(existing.first_server_sequence) !== firstServerSequence
    || !constantTimeEqual(existing.chain_digest, digest)) {
    throw new MaintenanceError(409, "checkpoint_conflict");
  }
  return {
    checkpoint_id: Number(existing.checkpoint_id),
    first_server_sequence: firstServerSequence,
    last_server_sequence: lastServerSequence,
    chain_digest: digest,
  };
}

export async function verifyIntegrityCheckpoint(
  db: D1Database,
  input: { ownerId: string; installationId: string; checkpointId: number },
): Promise<{ checkpoint_id: number; valid: true; first_server_sequence: number; last_server_sequence: number }> {
  const row = await db.prepare(
    "SELECT first_server_sequence, last_server_sequence, chain_digest FROM dw_integrity_checkpoints " +
    "WHERE checkpoint_id = ? AND owner_id = ? AND installation_id = ?"
  ).bind(input.checkpointId, input.ownerId, input.installationId).first<{
    first_server_sequence: number; last_server_sequence: number; chain_digest: string;
  }>();
  if (!row) throw new MaintenanceError(404, "checkpoint_not_found");
  await verifyEventChain(db, {
    ownerId: input.ownerId,
    installationId: input.installationId,
    throughServerSequence: Number(row.last_server_sequence),
  });
  const actual = await rangeDigest(db, {
    ownerId: input.ownerId,
    installationId: input.installationId,
    first: Number(row.first_server_sequence),
    last: Number(row.last_server_sequence),
  });
  if (!constantTimeEqual(actual, row.chain_digest)) throw new MaintenanceError(503, "checkpoint_digest_mismatch");
  return {
    checkpoint_id: input.checkpointId,
    valid: true,
    first_server_sequence: Number(row.first_server_sequence),
    last_server_sequence: Number(row.last_server_sequence),
  };
}

export async function recordMemoryTombstone(
  db: D1Database,
  input: { ownerId: string; actorInstallationId: string; throughServerSequence: number; reasonCode: string },
): Promise<{ tombstone_id: string; through_server_sequence: number; reason_code: string }> {
  const { ownerId, actorInstallationId, throughServerSequence, reasonCode } = input;
  if (!Number.isSafeInteger(throughServerSequence) || throughServerSequence < 1
    || !["owner_request", "retention_policy", "security_incident"].includes(reasonCode)) {
    throw new MaintenanceError(400, "invalid_tombstone");
  }
  await activeInstallation(db, ownerId, actorInstallationId);
  const latest = await db.prepare(
    "SELECT COALESCE(MAX(server_sequence), 0) AS latest FROM dw_memory_events WHERE owner_id = ?"
  ).bind(ownerId).first<{ latest: number }>();
  const current = await tombstoneCutoff(db, ownerId);
  if (throughServerSequence > Number(latest?.latest || 0)) throw new MaintenanceError(409, "tombstone_cursor_ahead");
  if (throughServerSequence < current) throw new MaintenanceError(409, "tombstone_cursor_regression");
  const tombstoneId = crypto.randomUUID();
  const results = await db.batch([
    db.prepare(
      "INSERT INTO dw_memory_tombstones (tombstone_id, owner_id, actor_installation_id, through_server_sequence, reason_code) " +
      "SELECT ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM dw_installations WHERE installation_id = ? AND owner_id = ? AND status = 'active') " +
      "AND ? <= (SELECT COALESCE(MAX(server_sequence), 0) FROM dw_memory_events WHERE owner_id = ?) " +
      "AND ? >= (SELECT COALESCE(MAX(through_server_sequence), 0) FROM dw_memory_tombstones WHERE owner_id = ?) " +
      "ON CONFLICT(owner_id, through_server_sequence) DO NOTHING RETURNING tombstone_id"
    ).bind(tombstoneId, ownerId, actorInstallationId, throughServerSequence, reasonCode,
      actorInstallationId, ownerId, throughServerSequence, ownerId, throughServerSequence, ownerId),
    db.prepare(
      "INSERT INTO dw_security_audit (installation_id, action, outcome, http_status) " +
      "SELECT ?, 'memory_tombstone', 'created', 201 WHERE changes() = 1"
    ).bind(actorInstallationId),
  ]);
  const inserted = results[0]?.results?.[0] as { tombstone_id?: string } | undefined;
  if (inserted?.tombstone_id) {
    return { tombstone_id: inserted.tombstone_id, through_server_sequence: throughServerSequence, reason_code: reasonCode };
  }
  const existing = await db.prepare(
    "SELECT tombstone_id, reason_code FROM dw_memory_tombstones WHERE owner_id = ? AND through_server_sequence = ?"
  ).bind(ownerId, throughServerSequence).first<{ tombstone_id: string; reason_code: string }>();
  if (existing && existing.reason_code === reasonCode) {
    return { tombstone_id: existing.tombstone_id, through_server_sequence: throughServerSequence, reason_code: reasonCode };
  }
  const latestNow = await db.prepare(
    "SELECT COALESCE(MAX(server_sequence), 0) AS latest FROM dw_memory_events WHERE owner_id = ?"
  ).bind(ownerId).first<{ latest: number }>();
  const cutoffNow = await tombstoneCutoff(db, ownerId);
  if (throughServerSequence > Number(latestNow?.latest || 0)) throw new MaintenanceError(409, "tombstone_cursor_ahead");
  if (throughServerSequence < cutoffNow) throw new MaintenanceError(409, "tombstone_cursor_regression");
  throw new MaintenanceError(409, "tombstone_conflict");
}

export async function createSnapshot(
  db: D1Database,
  input: {
    ownerId: string;
    installationId: string;
    coveredServerSequence: number;
    payload: Record<string, unknown>;
    expectedVersion: number;
    keyring: Keyring;
    schemaVersion?: number;
  },
): Promise<{ snapshot_id: string; snapshot_version: number; covered_server_sequence: number; previous_snapshot_id: string | null; payload_digest: string }> {
  const { ownerId, installationId, coveredServerSequence, payload, expectedVersion } = input;
  const schemaVersion = input.schemaVersion ?? 1;
  if (!Number.isSafeInteger(coveredServerSequence) || coveredServerSequence < 0
    || !Number.isSafeInteger(expectedVersion) || expectedVersion < 0 || schemaVersion !== 1
    || payload === null || typeof payload !== "object" || Array.isArray(payload)) {
    throw new MaintenanceError(400, "invalid_snapshot");
  }
  const serialized = encoder.encode(canonicalJson(payload));
  if (!serialized.byteLength || serialized.byteLength > 1_048_576) throw new MaintenanceError(413, "snapshot_payload_too_large");
  await activeInstallation(db, ownerId, installationId);
  const cutoff = await tombstoneCutoff(db, ownerId);
  if (coveredServerSequence <= cutoff) throw new MaintenanceError(409, "snapshot_covered_by_tombstone");
  const marker = payload.tombstone_through_server_sequence;
  if (!Number.isSafeInteger(marker) || marker !== cutoff) throw new MaintenanceError(409, "snapshot_tombstone_marker_mismatch");
  const chain = await verifyEventChain(db, { ownerId, installationId, throughServerSequence: coveredServerSequence });
  if (chain.last_server_sequence !== coveredServerSequence) throw new MaintenanceError(409, "snapshot_cursor_not_on_event");

  const head = await db.prepare(
    "SELECT snapshot_id, snapshot_version, covered_server_sequence FROM dw_snapshot_heads WHERE installation_id = ? AND owner_id = ?"
  ).bind(installationId, ownerId).first<{
    snapshot_id: string; snapshot_version: number; covered_server_sequence: number;
  }>();
  const currentVersion = Number(head?.snapshot_version || 0);
  const currentCoverage = Number(head?.covered_server_sequence || 0);
  if (expectedVersion !== currentVersion) throw new MaintenanceError(409, "snapshot_version_conflict");
  if (coveredServerSequence <= currentCoverage) throw new MaintenanceError(409, "snapshot_coverage_regression");
  const snapshotId = crypto.randomUUID();
  const snapshotVersion = currentVersion + 1;
  const aad = {
    snapshot_id: snapshotId,
    installation_id: installationId,
    owner_id: ownerId,
    schema_version: schemaVersion,
    covered_server_sequence: coveredServerSequence,
    snapshot_version: snapshotVersion,
    tombstone_through_server_sequence: cutoff,
  };
  const encrypted = await encryptPayload(payload, aad, input.keyring);
  try {
    const results = await db.batch([
      db.prepare(
        "INSERT INTO dw_memory_snapshots (snapshot_id, owner_id, installation_id, schema_version, covered_server_sequence, " +
        "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, snapshot_version, previous_snapshot_id, tombstone_through_server_sequence) " +
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
      ).bind(snapshotId, ownerId, installationId, schemaVersion, coveredServerSequence,
        encrypted.ciphertext, encrypted.nonce, encrypted.keyId, encrypted.payloadDigest,
        snapshotVersion, head?.snapshot_id || null, cutoff),
      db.prepare(
        "INSERT INTO dw_snapshot_heads (installation_id, owner_id, snapshot_id, snapshot_version, covered_server_sequence) " +
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT(installation_id) DO UPDATE SET snapshot_id = excluded.snapshot_id, " +
        "snapshot_version = excluded.snapshot_version, covered_server_sequence = excluded.covered_server_sequence, updated_at = unixepoch() " +
        "WHERE dw_snapshot_heads.owner_id = excluded.owner_id AND dw_snapshot_heads.snapshot_version = ? RETURNING snapshot_version"
      ).bind(installationId, ownerId, snapshotId, snapshotVersion, coveredServerSequence, currentVersion),
      db.prepare(
        "INSERT INTO dw_security_audit (installation_id, action, outcome, http_status) " +
        "SELECT ?, 'memory_snapshot', 'created', 201 WHERE changes() = 1"
      ).bind(installationId),
    ]);
    if (!results[1]?.results?.length) throw new MaintenanceError(409, "snapshot_version_conflict");
  } catch (e) {
    if (e instanceof MaintenanceError) throw e;
    const message = e instanceof Error ? e.message : "";
    if (/snapshot_(version|head)_conflict/.test(message)) {
      throw new MaintenanceError(409, "snapshot_version_conflict");
    }
    throw new MaintenanceError(503, "snapshot_write_failed");
  }
  return {
    snapshot_id: snapshotId,
    snapshot_version: snapshotVersion,
    covered_server_sequence: coveredServerSequence,
    previous_snapshot_id: head?.snapshot_id || null,
    payload_digest: encrypted.payloadDigest,
  };
}

export async function restoreSnapshot(
  db: D1Database,
  input: { ownerId: string; installationId: string; snapshotId: string; keyring: Keyring },
): Promise<{ snapshot_id: string; snapshot_version: number; covered_server_sequence: number; payload: Record<string, unknown> }> {
  const row = await db.prepare(
    "SELECT snapshot_id, installation_id, owner_id, schema_version, covered_server_sequence, payload_ciphertext, payload_nonce, " +
    "encryption_key_id, payload_digest, snapshot_version, tombstone_through_server_sequence " +
    "FROM dw_memory_snapshots WHERE snapshot_id = ? AND owner_id = ? AND installation_id = ?"
  ).bind(input.snapshotId, input.ownerId, input.installationId).first<Record<string, unknown>>();
  if (!row) throw new MaintenanceError(404, "snapshot_not_found");
  const cutoff = await tombstoneCutoff(db, input.ownerId);
  const covered = Number(row.covered_server_sequence);
  const snapshotCutoff = Number(row.tombstone_through_server_sequence);
  if (covered <= cutoff || snapshotCutoff !== cutoff) throw new MaintenanceError(409, "snapshot_covered_by_tombstone");
  await verifyEventChain(db, {
    ownerId: input.ownerId,
    installationId: input.installationId,
    throughServerSequence: covered,
  });
  const aad = {
    snapshot_id: input.snapshotId,
    installation_id: input.installationId,
    owner_id: input.ownerId,
    schema_version: Number(row.schema_version),
    covered_server_sequence: covered,
    snapshot_version: Number(row.snapshot_version),
    tombstone_through_server_sequence: snapshotCutoff,
  };
  const payload = await decryptPayload(
    row.payload_ciphertext as Uint8Array,
    row.payload_nonce as Uint8Array,
    String(row.encryption_key_id),
    aad,
    String(row.payload_digest),
    input.keyring,
  );
  const marker = payload.tombstone_through_server_sequence;
  if (!Number.isSafeInteger(marker) || marker !== snapshotCutoff) {
    throw new MaintenanceError(503, "snapshot_tombstone_marker_mismatch");
  }
  return {
    snapshot_id: input.snapshotId,
    snapshot_version: Number(row.snapshot_version),
    covered_server_sequence: covered,
    payload,
  };
}


export async function loadLatestSnapshot(
  db: D1Database,
  input: { ownerId: string; installationId: string; keyring: Keyring },
): Promise<{ snapshot_id: string; snapshot_version: number; covered_server_sequence: number; payload: Record<string, unknown> } | null> {
  const head = await db.prepare(
    "SELECT snapshot_id FROM dw_snapshot_heads WHERE installation_id = ? AND owner_id = ?"
  ).bind(input.installationId, input.ownerId).first<{ snapshot_id: string }>();
  if (!head) {
    await activeInstallation(db, input.ownerId, input.installationId);
    return null;
  }
  return restoreSnapshot(db, {
    ownerId: input.ownerId,
    installationId: input.installationId,
    snapshotId: head.snapshot_id,
    keyring: input.keyring,
  });
}
