"""Transactional encrypted event ingestion and owner-scoped download."""
from __future__ import annotations

import hashlib
import hmac
from typing import Any, Mapping
from uuid import UUID

from psycopg import Connection

from .contracts import canonical_json, validate_event_envelope
from .encryption import EncryptionKeyring, EncryptionError
from .snapshots import tombstone_cutoff, SnapshotError


MAX_BATCH_EVENTS = 100
MAX_DOWNLOAD_LIMIT = 500
ZERO_DIGEST = "0" * 64


class MemoryEventError(ValueError):
    def __init__(self, status_code: int, code: str):
        super().__init__(code)
        self.status_code = status_code
        self.code = code


def _aad(*, event_id: str, installation_id: str, owner_id: str,
         local_sequence: int, event_type: str, schema_version: int) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "installation_id": installation_id,
        "owner_id": owner_id,
        "local_sequence": local_sequence,
        "event_type": event_type,
        "schema_version": schema_version,
    }


def _server_event_digest(*, client_digest: str, payload_digest: str,
                         previous_digest: str, installation_id: str,
                         local_sequence: int, event_type: str,
                         schema_version: int) -> str:
    material = {
        "client_event_digest": client_digest,
        "payload_digest": payload_digest,
        "previous_event_digest": previous_digest,
        "installation_id": installation_id,
        "local_sequence": local_sequence,
        "event_type": event_type,
        "schema_version": schema_version,
    }
    return hashlib.sha256(canonical_json(material).encode("utf-8")).hexdigest()


def ingest_event_batch(connection: Connection, *, owner_id: str,
                       installation_id: str, events: Any,
                       keyring: EncryptionKeyring) -> dict[str, Any]:
    if not isinstance(events, list) or not 1 <= len(events) <= MAX_BATCH_EVENTS:
        raise MemoryEventError(400, "invalid_event_batch")
    for event in events:
        try:
            validate_event_envelope(event)
        except (TypeError, ValueError):
            raise MemoryEventError(400, "invalid_event_envelope") from None
        if event["installation_id"] != installation_id:
            raise MemoryEventError(403, "installation_scope_mismatch")

    accepted: list[dict[str, Any]] = []
    with connection.transaction():
        installation = connection.execute(
            """SELECT status FROM dw_installations
               WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
            (installation_id, owner_id),
        ).fetchone()
        if installation is None or installation[0] != "active":
            raise MemoryEventError(403, "installation_scope_mismatch")
        connection.execute(
            """INSERT INTO dw_sync_cursors (installation_id, owner_id)
               VALUES (%s, %s) ON CONFLICT (installation_id) DO NOTHING""",
            (installation_id, owner_id),
        )
        cursor = connection.execute(
            """SELECT last_accepted_local_sequence FROM dw_sync_cursors
               WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
            (installation_id, owner_id),
        ).fetchone()
        if cursor is None:
            raise MemoryEventError(403, "installation_scope_mismatch")
        last_local_sequence = int(cursor[0])
        cutoff = tombstone_cutoff(connection, owner_id)
        previous = connection.execute(
            """SELECT event_digest FROM dw_memory_events
               WHERE installation_id=%s ORDER BY local_sequence DESC LIMIT 1""",
            (installation_id,),
        ).fetchone()
        previous_digest = previous[0] if previous else ZERO_DIGEST

        for event in events:
            existing = connection.execute(
                """SELECT server_sequence, owner_id, installation_id, client_event_digest
                   FROM dw_memory_events WHERE event_id=%s""",
                (UUID(event["event_id"]),),
            ).fetchone()
            if existing is not None:
                if int(existing[0]) <= cutoff:
                    raise MemoryEventError(410, "event_covered_by_tombstone")
                same_scope = existing[1] == owner_id and existing[2] == installation_id
                same_content = hmac.compare_digest(existing[3], event["digest"])
                if not same_scope or not same_content:
                    raise MemoryEventError(409, "event_id_conflict")
                accepted.append({
                    "event_id": event["event_id"],
                    "server_sequence": int(existing[0]),
                    "duplicate": True,
                })
                continue

            sequence = event["local_sequence"]
            if sequence != last_local_sequence + 1:
                raise MemoryEventError(409, "local_sequence_conflict")

            metadata = _aad(
                event_id=event["event_id"],
                installation_id=installation_id,
                owner_id=owner_id,
                local_sequence=sequence,
                event_type=event["event_type"],
                schema_version=event["schema_version"],
            )
            try:
                encrypted = keyring.encrypt(event["payload"], metadata)
            except EncryptionError:
                raise MemoryEventError(422, "payload_encryption_failed") from None
            event_digest = _server_event_digest(
                client_digest=event["digest"],
                payload_digest=encrypted.payload_digest,
                previous_digest=previous_digest,
                installation_id=installation_id,
                local_sequence=sequence,
                event_type=event["event_type"],
                schema_version=event["schema_version"],
            )
            row = connection.execute(
                """INSERT INTO dw_memory_events
                   (event_id, owner_id, installation_id, local_sequence, event_type,
                    schema_version, payload_ciphertext, payload_nonce, encryption_key_id,
                    payload_digest, client_event_digest, previous_event_digest, event_digest)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING server_sequence""",
                (
                    UUID(event["event_id"]), owner_id, installation_id, sequence,
                    event["event_type"], event["schema_version"], encrypted.ciphertext,
                    encrypted.nonce, encrypted.key_id, encrypted.payload_digest,
                    event["digest"], previous_digest, event_digest,
                ),
            ).fetchone()
            server_sequence = int(row[0])
            last_local_sequence = sequence
            previous_digest = event_digest
            accepted.append({
                "event_id": event["event_id"],
                "server_sequence": server_sequence,
                "duplicate": False,
            })

        connection.execute(
            """UPDATE dw_sync_cursors
               SET last_accepted_local_sequence=%s, updated_at=NOW()
               WHERE installation_id=%s AND owner_id=%s""",
            (last_local_sequence, installation_id, owner_id),
        )
    return {
        "accepted": accepted,
        "last_accepted_local_sequence": last_local_sequence,
    }


def download_events(connection: Connection, *, owner_id: str,
                    installation_id: str, after: int, limit: int,
                    keyring: EncryptionKeyring) -> dict[str, Any]:
    if isinstance(after, bool) or not isinstance(after, int) or after < 0:
        raise MemoryEventError(400, "invalid_cursor")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_DOWNLOAD_LIMIT:
        raise MemoryEventError(400, "invalid_page_limit")

    with connection.transaction():
        installation = connection.execute(
            """SELECT status FROM dw_installations
               WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
            (installation_id, owner_id),
        ).fetchone()
        if installation is None or installation[0] != "active":
            raise MemoryEventError(403, "installation_scope_mismatch")
        connection.execute(
            """INSERT INTO dw_sync_cursors (installation_id, owner_id)
               VALUES (%s, %s) ON CONFLICT (installation_id) DO NOTHING""",
            (installation_id, owner_id),
        )
        cursor = connection.execute(
            """SELECT last_delivered_server_sequence FROM dw_sync_cursors
               WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
            (installation_id, owner_id),
        ).fetchone()
        if cursor is None:
            raise MemoryEventError(403, "installation_scope_mismatch")

        rows = connection.execute(
            """SELECT server_sequence, event_id, owner_id, installation_id,
                      local_sequence, event_type, schema_version, payload_ciphertext,
                      payload_nonce, encryption_key_id, payload_digest,
                      client_event_digest, previous_event_digest, event_digest
               FROM dw_memory_events
               WHERE owner_id=%s AND server_sequence>%s
               ORDER BY server_sequence ASC LIMIT %s""",
            (owner_id, after, limit + 1),
        ).fetchall()

        page_rows = rows[:limit]
        result: list[dict[str, Any]] = []
        for row in page_rows:
            (server_sequence, event_id, row_owner, row_installation, local_sequence,
             event_type, schema_version, ciphertext, nonce, key_id, payload_digest,
             client_digest, previous_digest, event_digest) = row
            expected_previous = ZERO_DIGEST
            if local_sequence > 1:
                previous_row = connection.execute(
                    "SELECT event_digest FROM dw_memory_events WHERE installation_id=%s AND local_sequence=%s",
                    (row_installation, local_sequence - 1),
                ).fetchone()
                if previous_row is None:
                    raise MemoryEventError(503, "stored_event_chain_gap")
                expected_previous = previous_row[0]
            if not hmac.compare_digest(previous_digest, expected_previous):
                raise MemoryEventError(503, "stored_event_chain_mismatch")
            expected_event_digest = _server_event_digest(
                client_digest=client_digest,
                payload_digest=payload_digest,
                previous_digest=previous_digest,
                installation_id=row_installation,
                local_sequence=local_sequence,
                event_type=event_type,
                schema_version=schema_version,
            )
            if not hmac.compare_digest(event_digest, expected_event_digest):
                raise MemoryEventError(503, "stored_event_digest_mismatch")
            metadata = _aad(
                event_id=str(event_id),
                installation_id=row_installation,
                owner_id=row_owner,
                local_sequence=local_sequence,
                event_type=event_type,
                schema_version=schema_version,
            )
            try:
                payload = keyring.decrypt(
                    bytes(ciphertext), bytes(nonce), key_id, metadata, payload_digest
                )
            except EncryptionError:
                raise MemoryEventError(503, "stored_event_integrity_failure") from None
            envelope = {
                "schema_version": schema_version,
                "event_id": str(event_id),
                "installation_id": row_installation,
                "local_sequence": local_sequence,
                "event_type": event_type,
                "payload": payload,
                "digest": client_digest,
            }
            try:
                validate_event_envelope(envelope)
            except (TypeError, ValueError):
                raise MemoryEventError(503, "stored_event_contract_failure") from None
            result.append({
                "server_sequence": int(server_sequence),
                "envelope": envelope,
                "previous_event_digest": previous_digest,
                "event_digest": event_digest,
            })

        cutoff = tombstone_cutoff(connection, owner_id)
        effective_after = max(after, cutoff)
        if effective_after != after:
            rows = connection.execute(
                """SELECT server_sequence, event_id, owner_id, installation_id,
                          local_sequence, event_type, schema_version, payload_ciphertext,
                          payload_nonce, encryption_key_id, payload_digest,
                          client_event_digest, previous_event_digest, event_digest
                   FROM dw_memory_events
                   WHERE owner_id=%s AND server_sequence>%s
                   ORDER BY server_sequence ASC LIMIT %s""",
                (owner_id, effective_after, limit + 1),
            ).fetchall()
            page_rows = rows[:limit]
            result = []
            # Re-run the same authenticated materialization for the post-tombstone page.
            for row in page_rows:
                (server_sequence, event_id, row_owner, row_installation, local_sequence,
                 event_type, schema_version, ciphertext, nonce, key_id, payload_digest,
                 client_digest, previous_digest, event_digest) = row
                expected_previous = ZERO_DIGEST
                if local_sequence > 1:
                    previous_row = connection.execute(
                        "SELECT event_digest FROM dw_memory_events WHERE installation_id=%s AND local_sequence=%s",
                        (row_installation, local_sequence - 1),
                    ).fetchone()
                    if previous_row is None or not hmac.compare_digest(previous_digest, previous_row[0]):
                        raise MemoryEventError(503, "stored_event_chain_mismatch")
                    expected_previous = previous_row[0]
                if not hmac.compare_digest(previous_digest, expected_previous):
                    raise MemoryEventError(503, "stored_event_chain_mismatch")
                expected_event_digest = _server_event_digest(
                    client_digest=client_digest, payload_digest=payload_digest,
                    previous_digest=previous_digest, installation_id=row_installation,
                    local_sequence=local_sequence, event_type=event_type,
                    schema_version=schema_version,
                )
                if not hmac.compare_digest(event_digest, expected_event_digest):
                    raise MemoryEventError(503, "stored_event_digest_mismatch")
                metadata = _aad(
                    event_id=str(event_id), installation_id=row_installation,
                    owner_id=row_owner, local_sequence=local_sequence,
                    event_type=event_type, schema_version=schema_version,
                )
                try:
                    payload = keyring.decrypt(bytes(ciphertext), bytes(nonce), key_id, metadata, payload_digest)
                except EncryptionError:
                    raise MemoryEventError(503, "stored_event_integrity_failure") from None
                envelope = {
                    "schema_version": schema_version, "event_id": str(event_id),
                    "installation_id": row_installation, "local_sequence": local_sequence,
                    "event_type": event_type, "payload": payload, "digest": client_digest,
                }
                try:
                    validate_event_envelope(envelope)
                except (TypeError, ValueError):
                    raise MemoryEventError(503, "stored_event_contract_failure") from None
                result.append({
                    "server_sequence": int(server_sequence), "envelope": envelope,
                    "previous_event_digest": previous_digest, "event_digest": event_digest,
                })
        last_delivered = max(int(cursor[0]), cutoff)
        if page_rows:
            last_delivered = max(last_delivered, int(page_rows[-1][0]))
            connection.execute(
                """UPDATE dw_sync_cursors
                   SET last_delivered_server_sequence=%s, updated_at=NOW()
                   WHERE installation_id=%s AND owner_id=%s""",
                (last_delivered, installation_id, owner_id),
            )
    return {
        "events": result,
        "next_cursor": last_delivered,
        "tombstone_through_server_sequence": cutoff,
        "has_more": len(rows) > limit,
    }


def read_sync_state(connection: Connection, *, owner_id: str,
                    installation_id: str) -> dict[str, int]:
    with connection.transaction():
        installation = connection.execute(
            """SELECT status FROM dw_installations
               WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
            (installation_id, owner_id),
        ).fetchone()
        if installation is None or installation[0] != "active":
            raise MemoryEventError(403, "installation_scope_mismatch")
        connection.execute(
            """INSERT INTO dw_sync_cursors (installation_id, owner_id)
               VALUES (%s, %s) ON CONFLICT (installation_id) DO NOTHING""",
            (installation_id, owner_id),
        )
        row = connection.execute(
            """SELECT last_accepted_local_sequence, last_delivered_server_sequence
               FROM dw_sync_cursors WHERE installation_id=%s AND owner_id=%s""",
            (installation_id, owner_id),
        ).fetchone()
        if row is None:
            raise MemoryEventError(403, "installation_scope_mismatch")
    return {
        "last_accepted_local_sequence": int(row[0]),
        "last_delivered_server_sequence": int(row[1]),
        "tombstone_through_server_sequence": tombstone_cutoff(connection, owner_id),
    }
