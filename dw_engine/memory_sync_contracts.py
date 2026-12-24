"""Versioned, privacy-filtered envelopes for optional hosted DW memory sync.

This module is deliberately a data contract only: it performs no networking,
credential access, repository writes, or self-modification.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import uuid
from typing import Any

CURRENT_SCHEMA_VERSION = 1
MAX_PAYLOAD_BYTES = 16_384
MAX_FIELD_LENGTH = 4_096

_EVENT_FIELDS = {
    "engineering_task": {"task_id", "status", "phase"},
    "validation_result": {"task_id", "passed", "check_id"},
    "phase_acceptance": {"phase", "status"},
    "decision": {"decision_id"},
    "verified_repair_pattern": {
        "task_id", "failure_fingerprint", "repair_fingerprint",
        "language", "topic", "failure_class", "resolution_class", "verified_checks",
    },
}
_FORBIDDEN_KEY = re.compile(
    r"(secret|token|password|credential|private.?key|api.?key|authorization|"
    r"cookie|environment|env_vars?|file.?content|source.?code|sqlite|database|"
    r"memory.?dump|raw.?file|path|prompt|transcript)",
    re.IGNORECASE,
)
_SENSITIVE_VALUE = re.compile(
    r"(-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\bBearer\s+[A-Za-z0-9._~+/=-]{12,}|"
    r"\b(?:sk|gh[pousr]_[A-Za-z0-9]{12,})\b)",
    re.IGNORECASE,
)


class SyncContractError(ValueError):
    """Raised when a record is incompatible or unsafe to synchronize."""


def canonical_json(value: Any) -> str:
    """Serialize JSON deterministically, rejecting non-JSON values."""
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise SyncContractError("Value is not valid canonical JSON.") from exc


def _validate_payload(event_type: str, payload: Any) -> dict[str, Any]:
    allowed = _EVENT_FIELDS.get(event_type)
    if allowed is None:
        raise SyncContractError("Event type is not approved for hosted synchronization.")
    if not isinstance(payload, dict) or not payload:
        raise SyncContractError("Payload must be a non-empty object.")
    if set(payload) - allowed:
        raise SyncContractError("Payload contains fields outside the approved metadata allowlist.")
    clean: dict[str, Any] = {}
    for key, value in payload.items():
        if not isinstance(key, str) or _FORBIDDEN_KEY.search(key):
            raise SyncContractError("Payload contains a prohibited field.")
        if value is None or isinstance(value, bool) or isinstance(value, int):
            clean[key] = value
            continue
        if isinstance(value, str):
            if len(value) > MAX_FIELD_LENGTH or _SENSITIVE_VALUE.search(value):
                raise SyncContractError("Payload contains oversized or sensitive text.")
            clean[key] = value
            continue
        raise SyncContractError("Payload values must be scalar metadata.")
    if event_type in {"engineering_task", "validation_result"}:
        task_id = clean.get("task_id")
        if not isinstance(task_id, str) or not re.fullmatch(r"task-[a-z0-9-]{1,64}", task_id):
            raise SyncContractError("Task ID must be a bounded opaque identifier.")
    if event_type == "engineering_task":
        if clean.get("status") not in {"planned", "completed", "blocked", "merged"}:
            raise SyncContractError("Engineering task status is invalid.")
        if "phase" in clean and (isinstance(clean["phase"], bool) or not isinstance(clean["phase"], int) or not 0 <= clean["phase"] <= 30):
            raise SyncContractError("Engineering task phase is invalid.")
    if event_type == "validation_result":
        if not isinstance(clean.get("passed"), bool):
            raise SyncContractError("Validation result must contain a boolean outcome.")
        if not isinstance(clean.get("check_id"), str) or not re.fullmatch(r"check-[a-z0-9-]{1,48}", clean["check_id"]):
            raise SyncContractError("Validation check ID is invalid.")
    if event_type == "phase_acceptance":
        if isinstance(clean.get("phase"), bool) or not isinstance(clean.get("phase"), int) or not 0 <= clean["phase"] <= 30:
            raise SyncContractError("Phase number is invalid.")
        if clean.get("status") not in {"accepted", "rejected", "pending"}:
            raise SyncContractError("Phase acceptance status is invalid.")
    if event_type == "decision":
        if not isinstance(clean.get("decision_id"), str) or not re.fullmatch(r"decision-[a-z0-9-]{1,48}", clean["decision_id"]):
            raise SyncContractError("Decision ID is invalid.")
    if event_type == "verified_repair_pattern":
        if not isinstance(clean.get("task_id"), str) or not re.fullmatch(r"task-[a-f0-9]{16}", clean["task_id"]):
            raise SyncContractError("Repair task ID must be an opaque digest identifier.")
        for field in ("failure_fingerprint", "repair_fingerprint"):
            if not isinstance(clean.get(field), str) or not re.fullmatch(r"[a-f0-9]{64}", clean[field]):
                raise SyncContractError("Repair fingerprints must be SHA-256 digests.")
        if clean.get("language") not in {"python", "javascript", "typescript", "cpp", "html", "css", "java", "kotlin", "go", "rust", "unknown"}:
            raise SyncContractError("Repair language is not in the supported allowlist.")
        if clean.get("topic") not in {"algorithm", "parser", "testing", "compiler", "web", "database", "runtime", "architecture", "other"}:
            raise SyncContractError("Repair topic is not in the supported allowlist.")
        if clean.get("failure_class") not in {"syntax", "typecheck", "test_assertion", "lint", "build", "quality_gate", "unknown"}:
            raise SyncContractError("Repair failure class is invalid.")
        if clean.get("resolution_class") not in {"bounded_repair_passed", "manual_fix_passed"}:
            raise SyncContractError("Repair resolution class is invalid.")
        if isinstance(clean.get("verified_checks"), bool) or not isinstance(clean.get("verified_checks"), int) or not 1 <= clean["verified_checks"] <= 100:
            raise SyncContractError("Verified check count must be between 1 and 100.")
    encoded = canonical_json(clean).encode("utf-8")
    if len(encoded) > MAX_PAYLOAD_BYTES:
        raise SyncContractError("Payload exceeds the hosted synchronization size limit.")
    return clean


def create_event_envelope(
    *,
    event_id: str,
    installation_id: str,
    local_sequence: int,
    event_type: str,
    payload: dict[str, Any],
    schema_version: int = CURRENT_SCHEMA_VERSION,
) -> dict[str, Any]:
    """Create a deterministic envelope; callers must reuse its ID on retries."""
    try:
        normalized_id = str(uuid.UUID(event_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise SyncContractError("Event ID must be a UUID.") from exc
    if normalized_id != event_id.lower():
        raise SyncContractError("Event ID must use canonical UUID form.")
    if not isinstance(installation_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation_id):
        raise SyncContractError("Installation ID is invalid.")
    if isinstance(local_sequence, bool) or not isinstance(local_sequence, int) or local_sequence < 1:
        raise SyncContractError("Local sequence must be a positive integer.")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version != CURRENT_SCHEMA_VERSION:
        raise SyncContractError("Unsupported memory sync schema version.")
    safe_payload = _validate_payload(event_type, payload)
    envelope = {
        "schema_version": schema_version,
        "event_id": normalized_id,
        "installation_id": installation_id,
        "local_sequence": local_sequence,
        "event_type": event_type,
        "payload": safe_payload,
    }
    envelope["digest"] = hashlib.sha256(canonical_json(envelope).encode("utf-8")).hexdigest()
    return envelope


def validate_event_envelope(envelope: Any) -> None:
    """Validate an untrusted envelope and its content digest."""
    required = {
        "schema_version", "event_id", "installation_id", "local_sequence",
        "event_type", "payload", "digest",
    }
    if not isinstance(envelope, dict) or set(envelope) != required:
        raise SyncContractError("Memory sync envelope has an invalid shape.")
    schema_version = envelope.get("schema_version")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version != CURRENT_SCHEMA_VERSION:
        raise SyncContractError("Unsupported memory sync schema version.")
    expected = create_event_envelope(
        event_id=envelope["event_id"],
        installation_id=envelope["installation_id"],
        local_sequence=envelope["local_sequence"],
        event_type=envelope["event_type"],
        payload=envelope["payload"],
        schema_version=envelope["schema_version"],
    )
    if not isinstance(envelope["digest"], str) or not hmac.compare_digest(
        envelope["digest"], expected["digest"]
    ):
        raise SyncContractError("Memory sync envelope digest mismatch.")
