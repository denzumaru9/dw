import { describe, expect, it } from "vitest";
import { canonicalJson, validateEventEnvelope } from "../src/contracts";
import { sha256Hex } from "../src/auth";

async function makeEvent(schemaVersion = 1) {
  const base = {
    schema_version: schemaVersion,
    event_id: "00000000-0000-4000-8000-000000000101",
    installation_id: "install-01",
    local_sequence: 1,
    event_type: "engineering_task",
    payload: { task_id: "task-01", status: "completed" },
  };
  return { ...base, digest: await sha256Hex(canonicalJson(base)) };
}

async function makeRepairPatternEvent() {
  const base = {
    schema_version: 1,
    event_id: "00000000-0000-4000-8000-000000000102",
    installation_id: "install-01",
    local_sequence: 2,
    event_type: "verified_repair_pattern",
    payload: {
      task_id: "task-0123456789abcdef",
      failure_fingerprint: "a".repeat(64),
      repair_fingerprint: "b".repeat(64),
      language: "cpp",
      topic: "parser",
      failure_class: "syntax",
      resolution_class: "bounded_repair_passed",
      verified_checks: 4,
    },
  };
  return { ...base, digest: await sha256Hex(canonicalJson(base)) };
}

describe("gateway event contract", () => {
  it("accepts a canonical metadata-only event envelope", async () => {
    await expect(validateEventEnvelope(await makeEvent())).resolves.toBeUndefined();
  });

  it("matches the Python canonical JSON SHA-256 fixture", async () => {
    const fixture = {
      schema_version: 1,
      event_id: "00000000-0000-4000-8000-000000000101",
      installation_id: "install-01",
      local_sequence: 1,
      event_type: "engineering_task",
      payload: { task_id: "task-01", status: "completed" },
      digest: "7e31b7db5cacd230704ebcb97280400bc6e0fc3d86cb8266ae9aa831f8d231bf",
    };
    await expect(validateEventEnvelope(fixture)).resolves.toBeUndefined();
  });

  it("accepts encrypted verified repair-pattern metadata", async () => {
    await expect(validateEventEnvelope(await makeRepairPatternEvent())).resolves.toBeUndefined();
  });

  it("rejects unapproved repair topics and raw task identifiers", async () => {
    const event: any = await makeRepairPatternEvent();
    event.payload.topic = "arbitrary-free-text";
    event.digest = await sha256Hex(canonicalJson({
      schema_version: event.schema_version,
      event_id: event.event_id,
      installation_id: event.installation_id,
      local_sequence: event.local_sequence,
      event_type: event.event_type,
      payload: event.payload,
    }));
    await expect(validateEventEnvelope(event)).rejects.toThrow();
  });

  it("rejects unknown schema versions and digest tampering", async () => {
    await expect(validateEventEnvelope(await makeEvent(2))).rejects.toThrow();
    const event: any = await makeEvent();
    event.payload.status = "blocked";
    await expect(validateEventEnvelope(event)).rejects.toThrow();
  });

  it("rejects free-form or unapproved payload fields", async () => {
    const event: any = await makeEvent();
    event.payload = { task_id: "task-01", status: "completed", source_code: "private" };
    event.digest = await sha256Hex(canonicalJson({
      schema_version: event.schema_version,
      event_id: event.event_id,
      installation_id: event.installation_id,
      local_sequence: event.local_sequence,
      event_type: event.event_type,
      payload: event.payload,
    }));
    await expect(validateEventEnvelope(event)).rejects.toThrow();
  });
});
