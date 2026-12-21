import { env } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { createIntegrityCheckpoint, createSnapshot, loadLatestSnapshot, recordMemoryTombstone, restoreSnapshot, verifyIntegrityCheckpoint } from "../src/maintenance";
import { serverEventDigest, resolveKeyring, type D1Database, type Env } from "../src/worker";

const runtimeEnv = env as unknown as Env;

describe("D1 internal memory maintenance", () => {
  it("creates and verifies checkpoints, snapshots, and owner tombstones without public routes", async () => {
    const db = runtimeEnv.DB as D1Database;
    const installationId = "maint-" + crypto.randomUUID().replaceAll("-", "");
    const ownerId = "owner-" + crypto.randomUUID().replaceAll("-", "");
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(installationId, ownerId, "a".repeat(64)).run();

    const eventId = crypto.randomUUID();
    const clientDigest = "c".repeat(64);
    const payloadDigest = "b".repeat(64);
    const previousDigest = "0".repeat(64);
    const eventDigest = await serverEventDigest(
      clientDigest, payloadDigest, previousDigest, installationId, 1, "decision", 1,
    );
    const inserted = await db.prepare(
      "INSERT INTO dw_memory_events (event_id, owner_id, installation_id, local_sequence, event_type, schema_version, " +
      "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, client_event_digest, previous_event_digest, event_digest) " +
      "VALUES (?, ?, ?, 1, 'decision', 1, ?, ?, 'test-v1', ?, ?, ?, ?) RETURNING server_sequence"
    ).bind(
      eventId, ownerId, installationId, new Uint8Array([1]), new Uint8Array(12),
      payloadDigest, clientDigest, previousDigest, eventDigest,
    ).all<{ server_sequence: number }>();
    const serverSequence = Number(inserted.results?.[0]?.server_sequence);
    expect(serverSequence).toBeGreaterThan(0);

    const checkpoint = await createIntegrityCheckpoint(db, {
      ownerId, installationId, firstServerSequence: serverSequence, lastServerSequence: serverSequence,
    });
    const verified = await verifyIntegrityCheckpoint(db, {
      ownerId, installationId, checkpointId: checkpoint.checkpoint_id,
    });
    expect(verified.valid).toBe(true);

    const keyring = await resolveKeyring(runtimeEnv);
    const payload = { notes: "offline-first snapshot", tombstone_through_server_sequence: 0 };
    const snapshot = await createSnapshot(db, {
      ownerId, installationId, coveredServerSequence: serverSequence,
      payload, expectedVersion: 0, keyring,
    });
    const storedSnapshot = await db.prepare(
      "SELECT encryption_key_id, length(payload_nonce) AS nonce_length, length(payload_digest) AS digest_length " +
      "FROM dw_memory_snapshots WHERE snapshot_id = ?"
    ).bind(snapshot.snapshot_id).first<{
      encryption_key_id: string; nonce_length: number; digest_length: number;
    }>();
    expect(storedSnapshot).toMatchObject({
      encryption_key_id: "test-v1",
      nonce_length: 12,
      digest_length: 64,
    });
    expect(keyring.keys.has(storedSnapshot?.encryption_key_id || "")).toBe(true);
    const restored = await restoreSnapshot(db, {
      ownerId, installationId, snapshotId: snapshot.snapshot_id, keyring,
    });
    expect(restored.payload).toEqual(payload);
    expect(restored.snapshot_version).toBe(1);
    const latestSnapshot = await loadLatestSnapshot(db, { ownerId, installationId, keyring });
    expect(latestSnapshot?.snapshot_id).toBe(snapshot.snapshot_id);

    const tombstone = await recordMemoryTombstone(db, {
      ownerId, actorInstallationId: installationId,
      throughServerSequence: serverSequence, reasonCode: "owner_request",
    });
    const repeated = await recordMemoryTombstone(db, {
      ownerId, actorInstallationId: installationId,
      throughServerSequence: serverSequence, reasonCode: "owner_request",
    });
    expect(repeated.tombstone_id).toBe(tombstone.tombstone_id);
    await expect(
      restoreSnapshot(db, { ownerId, installationId, snapshotId: snapshot.snapshot_id, keyring }),
    ).rejects.toMatchObject({ code: "snapshot_covered_by_tombstone" });
  });
});
