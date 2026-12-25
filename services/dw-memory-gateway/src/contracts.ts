export const CURRENT_SCHEMA_VERSION = 1;
export const MAX_PAYLOAD_BYTES = 16_384;
export const MAX_FIELD_LENGTH = 4_096;

export type EventType =
  | "engineering_task"
  | "validation_result"
  | "phase_acceptance"
  | "decision"
  | "verified_repair_pattern";

export interface EventEnvelope {
  schema_version: number;
  event_id: string;
  installation_id: string;
  local_sequence: number;
  event_type: EventType;
  payload: Record<string, string | number | boolean | null>;
  digest: string;
}

export class ContractError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ContractError";
  }
}

const forbiddenKey = /(secret|token|password|credential|private.?key|api.?key|authorization|cookie|environment|env_vars?|file.?content|source.?code|sqlite|database|memory.?dump|raw.?file|path|prompt|transcript)/i;
const sensitiveValue = /(-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|\bBearer\s+[A-Za-z0-9._~+/=-]{12,}|\b(?:sk|gh[pousr]_[A-Za-z0-9]{12,})\b)/i;

const allowedFields: Record<EventType, ReadonlySet<string>> = {
  engineering_task: new Set(["task_id", "status", "phase"]),
  validation_result: new Set(["task_id", "passed", "check_id"]),
  phase_acceptance: new Set(["phase", "status"]),
  decision: new Set(["decision_id"]),
  verified_repair_pattern: new Set([
    "task_id", "failure_fingerprint", "repair_fingerprint",
    "language", "topic", "failure_class", "resolution_class", "verified_checks",
  ]),
};

function isPlainObject(value: unknown): value is Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
  const prototype = Object.getPrototypeOf(value);
  return prototype === Object.prototype || prototype === null;
}

export function canonicalJson(value: unknown): string {
  const normalize = (item: unknown): unknown => {
    if (item === null || typeof item === "string" || typeof item === "boolean") return item;
    if (typeof item === "number") {
      if (!Number.isFinite(item)) throw new ContractError("Value is not valid canonical JSON.");
      return item;
    }
    if (Array.isArray(item)) return item.map(normalize);
    if (isPlainObject(item)) {
      const output: Record<string, unknown> = {};
      for (const key of Object.keys(item).sort()) {
        const child = item[key];
        if (child === undefined) throw new ContractError("Value is not valid canonical JSON.");
        output[key] = normalize(child);
      }
      return output;
    }
    throw new ContractError("Value is not valid canonical JSON.");
  };
  try {
    return JSON.stringify(normalize(value));
  } catch (error) {
    if (error instanceof ContractError) throw error;
    throw new ContractError("Value is not valid canonical JSON.");
  }
}

function constantTimeEqual(left: string, right: string): boolean {
  if (left.length !== right.length) return false;
  let difference = 0;
  for (let index = 0; index < left.length; index += 1) {
    difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
  }
  return difference === 0;
}

function validatePayload(eventType: EventType, value: unknown): Record<string, string | number | boolean | null> {
  if (!isPlainObject(value) || Object.keys(value).length === 0) {
    throw new ContractError("Payload must be a non-empty object.");
  }
  const allowed = allowedFields[eventType];
  const keys = Object.keys(value);
  if (keys.some((key) => !allowed.has(key))) {
    throw new ContractError("Payload contains fields outside the approved metadata allowlist.");
  }
  const clean: Record<string, string | number | boolean | null> = {};
  for (const [key, item] of Object.entries(value)) {
    if (forbiddenKey.test(key)) throw new ContractError("Payload contains a prohibited field.");
    if (item === null || typeof item === "boolean" || (typeof item === "number" && Number.isSafeInteger(item))) {
      clean[key] = item;
      continue;
    }
    if (typeof item === "string") {
      if (Array.from(item).length > MAX_FIELD_LENGTH || sensitiveValue.test(item)) {
        throw new ContractError("Payload contains oversized or sensitive text.");
      }
      clean[key] = item;
      continue;
    }
    throw new ContractError("Payload values must be scalar metadata.");
  }
  if (eventType === "engineering_task" || eventType === "validation_result") {
    if (typeof clean.task_id !== "string" || !/^task-[a-z0-9-]{1,64}$/.test(clean.task_id)) {
      throw new ContractError("Task ID must be a bounded opaque identifier.");
    }
  }
  if (eventType === "engineering_task") {
    if (!["planned", "completed", "blocked", "merged"].includes(String(clean.status))) {
      throw new ContractError("Engineering task status is invalid.");
    }
    if ("phase" in clean && (
      typeof clean.phase !== "number"
      || !Number.isSafeInteger(clean.phase)
      || clean.phase < 0
      || clean.phase > 30
    )) {
      throw new ContractError("Engineering task phase is invalid.");
    }
  }
  if (eventType === "validation_result") {
    if (typeof clean.passed !== "boolean") throw new ContractError("Validation result must contain a boolean outcome.");
    if (typeof clean.check_id !== "string" || !/^check-[a-z0-9-]{1,48}$/.test(clean.check_id)) {
      throw new ContractError("Validation check ID is invalid.");
    }
  }
  if (eventType === "phase_acceptance") {
    if (typeof clean.phase !== "number" || !Number.isSafeInteger(clean.phase) || clean.phase < 0 || clean.phase > 30) {
      throw new ContractError("Phase number is invalid.");
    }
    if (!["accepted", "rejected", "pending"].includes(String(clean.status))) {
      throw new ContractError("Phase acceptance status is invalid.");
    }
  }
  if (eventType === "decision") {
    if (typeof clean.decision_id !== "string" || !/^decision-[a-z0-9-]{1,48}$/.test(clean.decision_id)) {
      throw new ContractError("Decision ID is invalid.");
    }
  }
  if (eventType === "verified_repair_pattern") {
    if (typeof clean.task_id !== "string" || !/^task-[a-f0-9]{16}$/.test(clean.task_id)) {
      throw new ContractError("Repair task ID must be an opaque digest identifier.");
    }
    for (const field of ["failure_fingerprint", "repair_fingerprint"] as const) {
      if (typeof clean[field] !== "string" || !/^[a-f0-9]{64}$/.test(clean[field] as string)) {
        throw new ContractError("Repair fingerprints must be SHA-256 digests.");
      }
    }
    if (!["python", "javascript", "typescript", "cpp", "html", "css", "java", "kotlin", "go", "rust", "unknown"].includes(String(clean.language))) {
      throw new ContractError("Repair language is not in the supported allowlist.");
    }
    if (!["algorithm", "parser", "testing", "compiler", "web", "database", "runtime", "architecture", "other"].includes(String(clean.topic))) {
      throw new ContractError("Repair topic is not in the supported allowlist.");
    }
    if (!["syntax", "typecheck", "test_assertion", "lint", "build", "quality_gate", "unknown"].includes(String(clean.failure_class))) {
      throw new ContractError("Repair failure class is invalid.");
    }
    if (!["bounded_repair_passed", "manual_fix_passed"].includes(String(clean.resolution_class))) {
      throw new ContractError("Repair resolution class is invalid.");
    }
    if (typeof clean.verified_checks !== "number" || !Number.isSafeInteger(clean.verified_checks) || clean.verified_checks < 1 || clean.verified_checks > 100) {
      throw new ContractError("Verified check count must be between 1 and 100.");
    }
  }
  if (new TextEncoder().encode(canonicalJson(clean)).byteLength > MAX_PAYLOAD_BYTES) {
    throw new ContractError("Payload exceeds the hosted synchronization size limit.");
  }
  return clean;
}

export async function validateEventEnvelope(value: unknown): Promise<void> {
  if (!isPlainObject(value)) throw new ContractError("Event envelope must be an object.");
  const required = [
    "schema_version", "event_id", "installation_id", "local_sequence",
    "event_type", "payload", "digest",
  ];
  if (Object.keys(value).length !== required.length || required.some((key) => !(key in value))) {
    throw new ContractError("Event envelope shape is invalid.");
  }
  if (typeof value.schema_version !== "number" || !Number.isSafeInteger(value.schema_version) || value.schema_version !== CURRENT_SCHEMA_VERSION) {
    throw new ContractError("Unsupported memory sync schema version.");
  }
  if (typeof value.event_id !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value.event_id)) {
    throw new ContractError("Event ID must use canonical UUID form.");
  }
  if (typeof value.installation_id !== "string" || !/^[A-Za-z0-9_-]{1,96}$/.test(value.installation_id)) {
    throw new ContractError("Installation ID is invalid.");
  }
  if (typeof value.local_sequence !== "number" || !Number.isSafeInteger(value.local_sequence) || value.local_sequence < 1) {
    throw new ContractError("Local sequence must be a positive integer.");
  }
  if (typeof value.event_type !== "string" || !Object.hasOwn(allowedFields, value.event_type)) {
    throw new ContractError("Event type is not approved for hosted synchronization.");
  }
  const payload = validatePayload(value.event_type as EventType, value.payload);
  if (typeof value.digest !== "string" || !/^[0-9a-f]{64}$/.test(value.digest)) {
    throw new ContractError("Event digest is invalid.");
  }
  const unsigned = {
    schema_version: value.schema_version,
    event_id: value.event_id,
    installation_id: value.installation_id,
    local_sequence: value.local_sequence,
    event_type: value.event_type,
    payload,
  };
  const digest = Array.from(
    new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonicalJson(unsigned)))),
    (byte) => byte.toString(16).padStart(2, "0"),
  ).join("");
  if (!constantTimeEqual(digest, value.digest)) throw new ContractError("Event digest does not match its content.");
}
