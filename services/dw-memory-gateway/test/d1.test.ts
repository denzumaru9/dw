import { env } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { handleMemoryRequest, type D1Database, type Env } from "../src/worker";

const runtimeEnv = env as unknown as Env;

function uuid(): string {
  return crypto.randomUUID();
}

describe("D1 memory Worker persistence", () => {
  it("reports ready after applying the D1 migration and test keyring", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), runtimeEnv);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "ready", service: "dw-memory-worker" });
  });

  it("atomically gates event insertion on cursor CAS and preserves append-only records", async () => {
    const db = runtimeEnv.DB as D1Database;
    const installationId = "test-" + uuid().replaceAll("-", "");
    const ownerId = "owner-" + uuid().replaceAll("-", "");
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(installationId, ownerId, "a".repeat(64)).run();
    await db.prepare(
      "INSERT INTO dw_sync_cursors (installation_id, owner_id) VALUES (?, ?)"
    ).bind(installationId, ownerId).run();

    const firstEventId = uuid();
    const eventInsert = (eventId: string, sequence: number) => db.prepare(
      "INSERT INTO dw_memory_events (event_id, owner_id, installation_id, local_sequence, event_type, schema_version, " +
      "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, client_event_digest, previous_event_digest, event_digest) " +
      "SELECT ?, ?, ?, ?, 'decision', 1, ?, ?, 'test-v1', ?, ?, ?, ? " +
      "WHERE changes() = 1 AND EXISTS (SELECT 1 FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ? AND last_accepted_local_sequence = ?) " +
      "AND EXISTS (SELECT 1 FROM dw_installations WHERE installation_id = ? AND owner_id = ? AND status = 'active') RETURNING server_sequence"
    ).bind(
      eventId, ownerId, installationId, sequence,
      new Uint8Array([1]), new Uint8Array(12),
      "b".repeat(64), "c".repeat(64), "d".repeat(64), "e".repeat(64),
      installationId, ownerId, sequence, installationId, ownerId,
    );

    const accepted = await db.batch([
      db.prepare(
        "UPDATE dw_sync_cursors SET last_accepted_local_sequence = 1 WHERE installation_id = ? AND owner_id = ? AND last_accepted_local_sequence = 0 RETURNING last_accepted_local_sequence"
      ).bind(installationId, ownerId),
      eventInsert(firstEventId, 1),
    ]);
    expect(accepted[0]?.results).toHaveLength(1);
    expect(accepted[1]?.results).toHaveLength(1);

    const rejected = await db.batch([
      db.prepare(
        "UPDATE dw_sync_cursors SET last_accepted_local_sequence = 2 WHERE installation_id = ? AND owner_id = ? AND last_accepted_local_sequence = 0 RETURNING last_accepted_local_sequence"
      ).bind(installationId, ownerId),
      eventInsert(uuid(), 2),
    ]);
    expect(rejected[0]?.results).toHaveLength(0);
    expect(rejected[1]?.results).toHaveLength(0);
    const count = await db.prepare(
      "SELECT COUNT(*) AS count FROM dw_memory_events WHERE installation_id = ?"
    ).bind(installationId).first<{ count: number }>();
    expect(Number(count?.count)).toBe(1);

    await expect(
      db.prepare("UPDATE dw_memory_events SET event_type = 'decision' WHERE event_id = ?")
        .bind(firstEventId).run(),
    ).rejects.toThrow(/append-only/i);
  });

  it("rejects snapshot version reuse when the head has advanced", async () => {
    const db = runtimeEnv.DB as D1Database;
    const installationId = "snapshot-" + uuid().replaceAll("-", "");
    const ownerId = "owner-" + uuid().replaceAll("-", "");
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(installationId, ownerId, "f".repeat(64)).run();
    const snapshotId = uuid();
    await db.prepare(
      "INSERT INTO dw_memory_snapshots (snapshot_id, owner_id, installation_id, schema_version, covered_server_sequence, " +
      "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, snapshot_version, previous_snapshot_id, tombstone_through_server_sequence) " +
      "VALUES (?, ?, ?, 1, 1, ?, ?, 'test-v1', ?, 1, NULL, 0)"
    ).bind(snapshotId, ownerId, installationId, new Uint8Array([1]), new Uint8Array(12), "1".repeat(64)).run();
    await db.prepare(
      "INSERT INTO dw_snapshot_heads (installation_id, owner_id, snapshot_id, snapshot_version, covered_server_sequence) VALUES (?, ?, ?, 1, 1)"
    ).bind(installationId, ownerId, snapshotId).run();
    await expect(
      db.prepare(
        "INSERT INTO dw_memory_snapshots (snapshot_id, owner_id, installation_id, schema_version, covered_server_sequence, " +
        "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, snapshot_version, previous_snapshot_id, tombstone_through_server_sequence) " +
        "VALUES (?, ?, ?, 1, 2, ?, ?, 'test-v1', ?, 1, NULL, 0)"
      ).bind(uuid(), ownerId, installationId, new Uint8Array([2]), new Uint8Array(12), "2".repeat(64)).run(),
    ).rejects.toThrow(/snapshot_version_conflict/i);
  });
});
