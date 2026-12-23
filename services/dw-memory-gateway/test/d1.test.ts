import { env } from "cloudflare:workers";
import { describe, expect, it } from "vitest";
import { encryptPayload, handleMemoryRequest, resolveKeyring, serverEventDigest, type D1Database, type Env } from "../src/worker";
import { canonicalJson } from "../src/contracts";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";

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


  it("authenticates, uploads, encrypts, downloads, and rejects nonce replay", async () => {
    const db = runtimeEnv.DB as D1Database;
    const installationId = "api-" + uuid().replaceAll("-", "");
    const ownerId = "owner-" + uuid().replaceAll("-", "");
    const token = "dw-installation-token-for-d1-tests-0123456789";
    const tokenHash = await sha256Hex(token);
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(installationId, ownerId, tokenHash).run();

    const eventId = uuid();
    const unsigned = {
      schema_version: 1,
      event_id: eventId,
      installation_id: installationId,
      local_sequence: 1,
      event_type: "decision",
      payload: { decision_id: "decision-d1-integration" },
    };
    const event = { ...unsigned, digest: await sha256Hex(new TextEncoder().encode(canonicalJson(unsigned))) };
    const body = JSON.stringify({ events: [event] });
    const bodyBytes = new TextEncoder().encode(body);
    const bodyDigest = await sha256Hex(bodyBytes);
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = uuid();
    const keyId = "installation-v1";
    const path = "/v1/memory/events:batch";
    const signature = await signGatewayRequest({
      method: "POST",
      pathAndQuery: path,
      timestamp,
      nonce,
      bodyDigest,
      installationId,
      keyId,
      secret: token,
    });
    const headers = {
      authorization: "Bearer " + token,
      "content-type": "application/json",
      "x-dw-installation-id": installationId,
      "x-dw-gateway-key-id": keyId,
      "x-dw-gateway-timestamp": timestamp,
      "x-dw-gateway-nonce": nonce,
      "x-dw-body-sha256": bodyDigest,
      "x-dw-gateway-signature": signature,
    };
    const uploadResponse = await handleMemoryRequest(
      new Request("https://dw.example" + path, { method: "POST", headers, body }),
      runtimeEnv,
    );
    expect(uploadResponse.status).toBe(200);
    const uploadResult = await uploadResponse.json() as {
      accepted: Array<{ event_id: string; server_sequence: number; duplicate: boolean }>;
      last_accepted_local_sequence: number;
    };
    expect(uploadResult.accepted).toHaveLength(1);
    expect(uploadResult.accepted[0].event_id).toBe(eventId);
    expect(uploadResult.accepted[0].duplicate).toBe(false);
    expect(uploadResult.last_accepted_local_sequence).toBe(1);

    const replayResponse = await handleMemoryRequest(
      new Request("https://dw.example" + path, { method: "POST", headers, body }),
      runtimeEnv,
    );
    expect(replayResponse.status).toBe(409);
    expect(await replayResponse.json()).toEqual({ error: "gateway_nonce_replayed" });

    const secondUnsigned = {
      schema_version: 1,
      event_id: uuid(),
      installation_id: installationId,
      local_sequence: 2,
      event_type: "decision",
      payload: { decision_id: "decision-d1-concurrent" },
    };
    const secondEvent = {
      ...secondUnsigned,
      digest: await sha256Hex(new TextEncoder().encode(canonicalJson(secondUnsigned))),
    };
    const secondBody = JSON.stringify({ events: [secondEvent] });
    const secondBodyDigest = await sha256Hex(new TextEncoder().encode(secondBody));
    const makeConcurrentUpload = async () => {
      const concurrentTimestamp = String(Math.floor(Date.now() / 1000));
      const concurrentNonce = uuid();
      const concurrentSignature = await signGatewayRequest({
        method: "POST",
        pathAndQuery: path,
        timestamp: concurrentTimestamp,
        nonce: concurrentNonce,
        bodyDigest: secondBodyDigest,
        installationId,
        keyId,
        secret: token,
      });
      return new Request("https://dw.example" + path, {
        method: "POST",
        headers: {
          authorization: "Bearer " + token,
          "content-type": "application/json",
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": keyId,
          "x-dw-gateway-timestamp": concurrentTimestamp,
          "x-dw-gateway-nonce": concurrentNonce,
          "x-dw-body-sha256": secondBodyDigest,
          "x-dw-gateway-signature": concurrentSignature,
        },
        body: secondBody,
      });
    };
    const [concurrentRequestA, concurrentRequestB] = await Promise.all([
      makeConcurrentUpload(),
      makeConcurrentUpload(),
    ]);
    const concurrentResponses = await Promise.all([
      handleMemoryRequest(concurrentRequestA, runtimeEnv),
      handleMemoryRequest(concurrentRequestB, runtimeEnv),
    ]);
    expect(concurrentResponses.map((item) => item.status)).toEqual([200, 200]);
    const concurrentResults = await Promise.all(
      concurrentResponses.map((item) => item.json() as Promise<{
        accepted: Array<{ event_id: string; duplicate: boolean }>;
        last_accepted_local_sequence: number;
      }>),
    );
    const concurrentAcknowledgements = concurrentResults.flatMap((item) => item.accepted);
    expect(concurrentAcknowledgements).toHaveLength(2);
    expect(concurrentAcknowledgements.filter((item) => item.duplicate)).toHaveLength(1);
    expect(concurrentResults.every((item) => item.last_accepted_local_sequence === 2)).toBe(true);

    const otherInstallationId = "other-" + uuid().replaceAll("-", "");
    const otherOwnerId = "other-owner-" + uuid().replaceAll("-", "");
    const otherTokenHash = await sha256Hex("other-installation-token-for-isolation");
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(otherInstallationId, otherOwnerId, otherTokenHash).run();
    const otherUnsigned = {
      schema_version: 1,
      event_id: uuid(),
      installation_id: otherInstallationId,
      local_sequence: 1,
      event_type: "decision",
      payload: { decision_id: "decision-other-owner" },
    };
    const otherClientDigest = await sha256Hex(new TextEncoder().encode(canonicalJson(otherUnsigned)));
    const otherKeyring = await resolveKeyring(runtimeEnv);
    const otherAad = {
      event_id: otherUnsigned.event_id,
      owner_id: otherOwnerId,
      installation_id: otherInstallationId,
      local_sequence: 1,
      event_type: "decision",
      schema_version: 1,
    };
    const otherEncrypted = await encryptPayload(otherUnsigned.payload, otherAad, otherKeyring);
    const otherEventDigest = await serverEventDigest(
      otherClientDigest, otherEncrypted.payloadDigest, "0".repeat(64),
      otherInstallationId, 1, "decision", 1,
    );
    await db.prepare(
      "INSERT INTO dw_memory_events (event_id, owner_id, installation_id, local_sequence, event_type, schema_version, " +
      "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, client_event_digest, previous_event_digest, event_digest) " +
      "VALUES (?, ?, ?, 1, 'decision', 1, ?, ?, ?, ?, ?, ?, ?)"
    ).bind(
      otherUnsigned.event_id, otherOwnerId, otherInstallationId,
      otherEncrypted.ciphertext, otherEncrypted.nonce, otherEncrypted.keyId,
      otherEncrypted.payloadDigest, otherClientDigest, "0".repeat(64), otherEventDigest,
    ).run();

    const downloadPath = "/v1/memory/events?after=0&limit=50";
    const downloadTimestamp = String(Math.floor(Date.now() / 1000));
    const downloadNonce = uuid();
    const emptyDigest = await sha256Hex(new Uint8Array());
    const downloadSignature = await signGatewayRequest({
      method: "GET",
      pathAndQuery: downloadPath,
      timestamp: downloadTimestamp,
      nonce: downloadNonce,
      bodyDigest: emptyDigest,
      installationId,
      keyId,
      secret: token,
    });
    const downloadResponse = await handleMemoryRequest(
      new Request("https://dw.example" + downloadPath, {
        headers: {
          authorization: "Bearer " + token,
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": keyId,
          "x-dw-gateway-timestamp": downloadTimestamp,
          "x-dw-gateway-nonce": downloadNonce,
          "x-dw-body-sha256": emptyDigest,
          "x-dw-gateway-signature": downloadSignature,
        },
      }),
      runtimeEnv,
    );
    const downloadError = await downloadResponse.clone().json() as Record<string, unknown>;
    expect(downloadResponse.status, JSON.stringify(downloadError)).toBe(200);
    const downloadResult = await downloadResponse.json() as {
      events: Array<{ envelope: { event_id: string; installation_id: string; payload: Record<string, unknown> } }>;
      next_cursor: number;
      has_more: boolean;
    };
    expect(downloadResult.events).toHaveLength(2);
    expect(downloadResult.events[0].envelope.event_id).toBe(eventId);
    expect(downloadResult.events[0].envelope.payload).toEqual(unsigned.payload);
    expect(downloadResult.events[1].envelope.event_id).toBe(secondEvent.event_id);
    expect(downloadResult.events[1].envelope.payload).toEqual(secondUnsigned.payload);
    expect(downloadResult.events.every((item) => item.envelope.installation_id === installationId)).toBe(true);
    expect(downloadResult.next_cursor).toBeGreaterThan(uploadResult.accepted[0].server_sequence);
    expect(downloadResult.has_more).toBe(false);

    const statePath = "/v1/memory/sync-state";
    const stateTimestamp = String(Math.floor(Date.now() / 1000));
    const stateNonce = uuid();
    const stateDigest = await sha256Hex(new Uint8Array());
    const stateSignature = await signGatewayRequest({
      method: "GET", pathAndQuery: statePath, timestamp: stateTimestamp,
      nonce: stateNonce, bodyDigest: stateDigest, installationId, keyId, secret: token,
    });
    const invalidSignatureResponse = await handleMemoryRequest(
      new Request("https://dw.example" + statePath, {
        headers: {
          authorization: "Bearer " + token,
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": keyId,
          "x-dw-gateway-timestamp": stateTimestamp,
          "x-dw-gateway-nonce": stateNonce,
          "x-dw-body-sha256": stateDigest,
          "x-dw-gateway-signature": "0".repeat(64),
        },
      }),
      runtimeEnv,
    );
    expect(invalidSignatureResponse.status).toBe(401);

    await db.prepare("UPDATE dw_installations SET status = 'revoked', revoked_at = unixepoch() WHERE installation_id = ?")
      .bind(installationId).run();
    const revokedTimestamp = String(Math.floor(Date.now() / 1000));
    const revokedNonce = uuid();
    const revokedSignature = await signGatewayRequest({
      method: "GET", pathAndQuery: statePath, timestamp: revokedTimestamp,
      nonce: revokedNonce, bodyDigest: stateDigest, installationId, keyId, secret: token,
    });
    const revokedResponse = await handleMemoryRequest(
      new Request("https://dw.example" + statePath, {
        headers: {
          authorization: "Bearer " + token,
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": keyId,
          "x-dw-gateway-timestamp": revokedTimestamp,
          "x-dw-gateway-nonce": revokedNonce,
          "x-dw-body-sha256": stateDigest,
          "x-dw-gateway-signature": revokedSignature,
        },
      }),
      runtimeEnv,
    );
    expect(revokedResponse.status).toBe(403);
  });

  it("delivers terminal messages idempotently through claim, reply, and history", async () => {
    const db = runtimeEnv.DB as D1Database;
    const installationId = "terminal-" + uuid().replaceAll("-", "");
    const ownerId = "terminal-owner-" + uuid().replaceAll("-", "");
    const token = "dw-terminal-integration-token-0123456789";
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const signedRequest = async (method: string, path: string, payload?: Record<string, unknown>) => {
      const body = payload === undefined ? "" : JSON.stringify(payload);
      const bodyDigest = await sha256Hex(new TextEncoder().encode(body));
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = uuid();
      const keyId = "installation-v1";
      const signature = await signGatewayRequest({
        method,
        pathAndQuery: path,
        timestamp,
        nonce,
        bodyDigest,
        installationId,
        keyId,
        secret: token,
      });
      const headers: Record<string, string> = {
        authorization: "Bearer " + token,
        accept: "application/json",
        "x-dw-installation-id": installationId,
        "x-dw-gateway-key-id": keyId,
        "x-dw-gateway-timestamp": timestamp,
        "x-dw-gateway-nonce": nonce,
        "x-dw-body-sha256": bodyDigest,
        "x-dw-gateway-signature": signature,
      };
      if (payload !== undefined) headers["content-type"] = "application/json";
      return new Request("https://dw.example" + path, {
        method,
        headers,
        ...(payload === undefined ? {} : { body }),
      });
    };

    const clientMessageId = "terminal-" + uuid();
    const ownerText = "Phase 0 integration message";
    const sendPath = "/v1/terminal/messages";
    const send = () => signedRequest("POST", sendPath, {
      message_id: clientMessageId,
      text: ownerText,
    });
    const accepted = await handleMemoryRequest(await send(), runtimeEnv);
    expect(accepted.status).toBe(202);
    const acceptedMessage = (await accepted.json() as {
      message: { id: number; client_message_id: string; text: string };
    }).message;
    expect(acceptedMessage.client_message_id).toBe(clientMessageId);
    expect(acceptedMessage.text).toBe(ownerText);

    const duplicate = await handleMemoryRequest(await send(), runtimeEnv);
    expect(duplicate.status).toBe(202);
    const duplicateMessage = (await duplicate.json() as { message: { id: number } }).message;
    expect(duplicateMessage.id).toBe(acceptedMessage.id);

    const conflict = await handleMemoryRequest(
      await signedRequest("POST", sendPath, {
        message_id: clientMessageId,
        text: "different content with the same id",
      }),
      runtimeEnv,
    );
    expect(conflict.status).toBe(409);
    expect(await conflict.json()).toEqual({ error: "message_id_conflict" });

    const claimPath = "/v1/terminal/runner/claim";
    const claim = await handleMemoryRequest(
      await signedRequest("POST", claimPath, { limit: 10 }),
      runtimeEnv,
    );
    expect(claim.status).toBe(200);
    const claimed = (await claim.json() as {
      messages: Array<{ id: number; text: string; status: string }>;
    }).messages;
    expect(claimed).toHaveLength(1);
    expect(claimed[0]).toMatchObject({
      id: acceptedMessage.id,
      text: ownerText,
      status: "claimed",
    });

    const secondClaim = await handleMemoryRequest(
      await signedRequest("POST", claimPath, { limit: 10 }),
      runtimeEnv,
    );
    expect(secondClaim.status).toBe(200);
    expect((await secondClaim.json() as { messages: unknown[] }).messages).toHaveLength(0);

    // A runner crash after claiming must not strand the message permanently.
    await db.prepare(
      "UPDATE dw_terminal_messages SET claimed_at = unixepoch() - 601 WHERE id = ? AND status = 'claimed'"
    ).bind(acceptedMessage.id).run();
    const reclaimedResponse = await handleMemoryRequest(
      await signedRequest("POST", claimPath, { limit: 10 }),
      runtimeEnv,
    );
    expect(reclaimedResponse.status).toBe(200);
    const reclaimed = (await reclaimedResponse.json() as {
      messages: Array<{ id: number; status: string; text: string }>;
    }).messages;
    expect(reclaimed).toHaveLength(1);
    expect(reclaimed[0]).toMatchObject({
      id: acceptedMessage.id,
      status: "claimed",
      text: ownerText,
    });

    const replyPath = "/v1/terminal/runner/reply";
    const replyText = "Phase 0 integration reply";
    const replyRequest = () => signedRequest("POST", replyPath, {
      message_id: acceptedMessage.id,
      text: replyText,
    });
    const reply = await handleMemoryRequest(await replyRequest(), runtimeEnv);
    expect(reply.status).toBe(201);
    const replyMessage = (await reply.json() as {
      message: { id: number; direction: string; client_message_id: string; text: string };
    }).message;
    expect(replyMessage).toMatchObject({
      direction: "dw_to_owner",
      client_message_id: "reply:" + acceptedMessage.id,
      text: replyText,
    });

    const duplicateReply = await handleMemoryRequest(await replyRequest(), runtimeEnv);
    expect(duplicateReply.status).toBe(201);
    const duplicateReplyMessage = (await duplicateReply.json() as {
      message: { id: number };
    }).message;
    expect(duplicateReplyMessage.id).toBe(replyMessage.id);

    const conflictingReply = await handleMemoryRequest(
      await signedRequest("POST", replyPath, {
        message_id: acceptedMessage.id,
        text: "conflicting reply",
      }),
      runtimeEnv,
    );
    expect(conflictingReply.status).toBe(409);
    expect(await conflictingReply.json()).toEqual({ error: "reply_conflict" });

    const firstHistoryPage = await handleMemoryRequest(
      await signedRequest("GET", "/v1/terminal/history?after=0&limit=1"),
      runtimeEnv,
    );
    expect(firstHistoryPage.status).toBe(200);
    const firstMessages = (await firstHistoryPage.json() as {
      messages: Array<{ id: number; direction: string; client_message_id: string; text: string; status: string }>;
      next_cursor: number;
    });
    expect(firstMessages.messages).toHaveLength(1);
    expect(firstMessages.messages[0]).toMatchObject({
      id: acceptedMessage.id,
      direction: "owner_to_dw",
      client_message_id: clientMessageId,
      text: ownerText,
      status: "processed",
    });
    expect(firstMessages.next_cursor).toBe(acceptedMessage.id);

    const secondHistoryPage = await handleMemoryRequest(
      await signedRequest("GET", "/v1/terminal/history?after=" + firstMessages.next_cursor + "&limit=1"),
      runtimeEnv,
    );
    expect(secondHistoryPage.status).toBe(200);
    const secondMessages = (await secondHistoryPage.json() as {
      messages: Array<{ id: number; direction: string; client_message_id: string; text: string; status: string }>;
      next_cursor: number;
    });
    expect(secondMessages.messages).toHaveLength(1);
    expect(secondMessages.messages[0]).toMatchObject({
      id: replyMessage.id,
      direction: "dw_to_owner",
      client_message_id: "reply:" + acceptedMessage.id,
      text: replyText,
      status: "delivered",
    });
    expect(secondMessages.next_cursor).toBe(replyMessage.id);

    const count = await db.prepare(
      "SELECT COUNT(*) AS count FROM dw_terminal_messages WHERE owner_id = ?"
    ).bind(ownerId).first<{ count: number }>();
    expect(Number(count?.count)).toBe(2);
  });

  it("keeps a claimed source message when a reply id conflicts", async () => {
    const db = runtimeEnv.DB as D1Database;
    const installationId = "terminal-" + uuid().replaceAll("-", "");
    const ownerId = "terminal-owner-" + uuid().replaceAll("-", "");
    const token = "dw-terminal-conflict-token-0123456789";
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')"
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const signedRequest = async (method: string, path: string, payload?: Record<string, unknown>) => {
      const body = payload === undefined ? "" : JSON.stringify(payload);
      const bodyDigest = await sha256Hex(new TextEncoder().encode(body));
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = uuid();
      const keyId = "installation-v1";
      const signature = await signGatewayRequest({
        method,
        pathAndQuery: path,
        timestamp,
        nonce,
        bodyDigest,
        installationId,
        keyId,
        secret: token,
      });
      const headers: Record<string, string> = {
        authorization: "Bearer " + token,
        accept: "application/json",
        "x-dw-installation-id": installationId,
        "x-dw-gateway-key-id": keyId,
        "x-dw-gateway-timestamp": timestamp,
        "x-dw-gateway-nonce": nonce,
        "x-dw-body-sha256": bodyDigest,
        "x-dw-gateway-signature": signature,
      };
      if (payload !== undefined) headers["content-type"] = "application/json";
      return new Request("https://dw.example" + path, {
        method,
        headers,
        ...(payload === undefined ? {} : { body }),
      });
    };

    const clientMessageId = "terminal-" + uuid();
    const send = await handleMemoryRequest(
      await signedRequest("POST", "/v1/terminal/messages", {
        message_id: clientMessageId,
        text: "source message",
      }),
      runtimeEnv,
    );
    expect(send.status).toBe(202);
    const source = (await send.json() as { message: { id: number } }).message;

    const claim = await handleMemoryRequest(
      await signedRequest("POST", "/v1/terminal/runner/claim", { limit: 10 }),
      runtimeEnv,
    );
    expect(claim.status).toBe(200);
    expect((await claim.json() as { messages: Array<{ id: number }> }).messages[0].id).toBe(source.id);

    const replyId = "reply:" + source.id;
    const existingText = "existing reply";
    const keyring = await resolveKeyring(runtimeEnv);
    const encrypted = await encryptPayload(
      { text: existingText },
      {
        owner_id: ownerId,
        installation_id: installationId,
        direction: "dw_to_owner",
        client_message_id: replyId,
        purpose: "dw-terminal-message-v1",
      },
      keyring,
    );
    await db.prepare(
      "INSERT INTO dw_terminal_messages " +
      "(owner_id,installation_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,status) " +
      "VALUES (?,?,'dw_to_owner',?,?,?,?,?,'delivered')"
    ).bind(
      ownerId,
      installationId,
      replyId,
      encrypted.ciphertext,
      encrypted.nonce,
      encrypted.keyId,
      encrypted.payloadDigest,
    ).run();

    const conflict = await handleMemoryRequest(
      await signedRequest("POST", "/v1/terminal/runner/reply", {
        message_id: source.id,
        text: "conflicting reply",
      }),
      runtimeEnv,
    );
    expect(conflict.status).toBe(409);
    expect(await conflict.json()).toEqual({ error: "reply_conflict" });

    const claimedSource = await db.prepare(
      "SELECT status, claimed_by FROM dw_terminal_messages WHERE id = ?"
    ).bind(source.id).first<{ status: string; claimed_by: string }>();
    expect(claimedSource).toMatchObject({
      status: "claimed",
      claimed_by: installationId,
    });

    const recovered = await handleMemoryRequest(
      await signedRequest("POST", "/v1/terminal/runner/reply", {
        message_id: source.id,
        text: existingText,
      }),
      runtimeEnv,
    );
    expect(recovered.status).toBe(201);
    const recoveredSource = await db.prepare(
      "SELECT status, claimed_by FROM dw_terminal_messages WHERE id = ?"
    ).bind(source.id).first<{ status: string; claimed_by: string | null }>();
    expect(recoveredSource).toMatchObject({
      status: "processed",
      claimed_by: null,
    });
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
