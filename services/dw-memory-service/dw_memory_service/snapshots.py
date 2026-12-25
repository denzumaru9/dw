"""Internal encrypted snapshot promotion and owner-directed tombstones.

These operations are intentionally not exposed as public HTTP routes.
"""
from __future__ import annotations

import hmac
from collections.abc import Mapping
from typing import Any
from uuid import uuid4

from psycopg import Connection

from .contracts import CURRENT_SCHEMA_VERSION, canonical_json
from .encryption import EncryptionError, EncryptionKeyring
from .events import ZERO_DIGEST
from .integrity import IntegrityError, verify_event_chain


class SnapshotError(ValueError):
    def __init__(self, status_code: int, code: str):
        super().__init__(code)
        self.status_code = status_code
        self.code = code


def tombstone_cutoff(connection: Connection, owner_id: str) -> int:
    row = connection.execute(
        """SELECT COALESCE(MAX(through_server_sequence), 0)
           FROM dw_memory_tombstones WHERE owner_id=%s""",
        (owner_id,),
    ).fetchone()
    return int(row[0])


def record_memory_tombstone(connection: Connection, *, owner_id: str,
                            actor_installation_id: str,
                            through_server_sequence: int,
                            reason_code: str) -> dict[str, Any]:
    if (isinstance(through_server_sequence, bool)
            or not isinstance(through_server_sequence, int)
            or through_server_sequence < 1
            or reason_code not in {"owner_request", "retention_policy", "security_incident"}):
        raise SnapshotError(400, "invalid_tombstone")
    with connection.transaction():
        connection.execute(
            """SELECT installation_id FROM dw_installations
               WHERE owner_id=%s ORDER BY installation_id FOR UPDATE""",
            (owner_id,),
        ).fetchall()
        actor = connection.execute(
            """SELECT status FROM dw_installations
               WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
            (actor_installation_id, owner_id),
        ).fetchone()
        if actor is None or actor[0] != "active":
            raise SnapshotError(403, "installation_scope_mismatch")
        latest = connection.execute(
            "SELECT COALESCE(MAX(server_sequence), 0) FROM dw_memory_events WHERE owner_id=%s",
            (owner_id,),
        ).fetchone()[0]
        if through_server_sequence > int(latest):
            raise SnapshotError(409, "tombstone_cursor_ahead")
        current = tombstone_cutoff(connection, owner_id)
        if through_server_sequence < current:
            raise SnapshotError(409, "tombstone_cursor_regression")
        inserted = connection.execute(
            """INSERT INTO dw_memory_tombstones
               (tombstone_id, owner_id, actor_installation_id,
                through_server_sequence, reason_code)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (owner_id, through_server_sequence) DO NOTHING
               RETURNING tombstone_id""",
            (uuid4(), owner_id, actor_installation_id, through_server_sequence, reason_code),
        ).fetchone()
        if inserted is None:
            row = connection.execute(
                """SELECT tombstone_id, reason_code FROM dw_memory_tombstones
                   WHERE owner_id=%s AND through_server_sequence=%s""",
                (owner_id, through_server_sequence),
            ).fetchone()
            if row is None or row[1] != reason_code:
                raise SnapshotError(409, "tombstone_conflict")
            tombstone_id = str(row[0])
        else:
            tombstone_id = str(inserted[0])
            connection.execute(
                """INSERT INTO dw_security_audit
                   (installation_id, action, outcome, http_status, request_id)
                   VALUES (%s, 'memory_tombstone', 'created', 201, NULL)""",
                (actor_installation_id,),
            )
    return {
        "tombstone_id": tombstone_id,
        "through_server_sequence": through_server_sequence,
        "reason_code": reason_code,
    }


def create_snapshot(connection: Connection, *, owner_id: str,
                    installation_id: str, covered_server_sequence: int,
                    payload: Mapping[str, Any], expected_version: int,
                    keyring: EncryptionKeyring,
                    schema_version: int = CURRENT_SCHEMA_VERSION) -> dict[str, Any]:
    if (isinstance(covered_server_sequence, bool)
            or not isinstance(covered_server_sequence, int)
            or covered_server_sequence < 0
            or isinstance(expected_version, bool)
            or not isinstance(expected_version, int)
            or expected_version < 0
            or schema_version != CURRENT_SCHEMA_VERSION
            or not isinstance(payload, Mapping)):
        raise SnapshotError(400, "invalid_snapshot")
    try:
        serialized = canonical_json(dict(payload)).encode("utf-8")
    except (TypeError, ValueError):
        raise SnapshotError(400, "invalid_snapshot_payload") from None
    if not serialized or len(serialized) > 1_048_576:
        raise SnapshotError(413, "snapshot_payload_too_large")

    try:
        with connection.transaction():
            actor = connection.execute(
                """SELECT status FROM dw_installations
                   WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
                (installation_id, owner_id),
            ).fetchone()
            if actor is None or actor[0] != "active":
                raise SnapshotError(403, "installation_scope_mismatch")
            current_tombstone_cutoff = tombstone_cutoff(connection, owner_id)
            if covered_server_sequence <= current_tombstone_cutoff:
                raise SnapshotError(409, "snapshot_covered_by_tombstone")
            marker = payload.get("tombstone_through_server_sequence")
            if (isinstance(marker, bool) or not isinstance(marker, int)
                    or marker != current_tombstone_cutoff):
                raise SnapshotError(409, "snapshot_tombstone_marker_mismatch")
            chain = verify_event_chain(
                connection, owner_id=owner_id, installation_id=installation_id,
                through_server_sequence=covered_server_sequence,
            )
            if chain["last_server_sequence"] != covered_server_sequence:
                raise SnapshotError(409, "snapshot_cursor_not_on_event")

            head = connection.execute(
                """SELECT snapshot_id, snapshot_version, covered_server_sequence
                   FROM dw_snapshot_heads
                   WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
                (installation_id, owner_id),
            ).fetchone()
            current_version = int(head[1]) if head else 0
            current_coverage = int(head[2]) if head else 0
            previous_snapshot_id = head[0] if head else None
            if expected_version != current_version:
                raise SnapshotError(409, "snapshot_version_conflict")
            if covered_server_sequence <= current_coverage:
                raise SnapshotError(409, "snapshot_coverage_not_advanced")

            snapshot_id = uuid4()
            snapshot_version = current_version + 1
            aad = {
                "snapshot_id": str(snapshot_id),
                "installation_id": installation_id,
                "owner_id": owner_id,
                "schema_version": schema_version,
                "covered_server_sequence": covered_server_sequence,
                "snapshot_version": snapshot_version,
                "tombstone_through_server_sequence": current_tombstone_cutoff,
            }
            encrypted = keyring.encrypt(dict(payload), aad)
            connection.execute(
                """INSERT INTO dw_memory_snapshots
                   (snapshot_id, owner_id, installation_id, schema_version,
                    covered_server_sequence, payload_ciphertext, payload_nonce,
                    encryption_key_id, payload_digest, snapshot_version, previous_snapshot_id,
                    tombstone_through_server_sequence)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    snapshot_id, owner_id, installation_id, schema_version,
                    covered_server_sequence, encrypted.ciphertext, encrypted.nonce,
                    encrypted.key_id, encrypted.payload_digest, snapshot_version,
                    previous_snapshot_id, current_tombstone_cutoff,
                ),
            )
            if head is None:
                connection.execute(
                    """INSERT INTO dw_snapshot_heads
                       (installation_id, owner_id, snapshot_id, snapshot_version,
                        covered_server_sequence)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (installation_id, owner_id, snapshot_id, snapshot_version, covered_server_sequence),
                )
            else:
                updated = connection.execute(
                    """UPDATE dw_snapshot_heads
                       SET snapshot_id=%s, snapshot_version=%s,
                           covered_server_sequence=%s, updated_at=NOW()
                       WHERE installation_id=%s AND owner_id=%s AND snapshot_version=%s""",
                    (
                        snapshot_id, snapshot_version, covered_server_sequence,
                        installation_id, owner_id, expected_version,
                    ),
                ).rowcount
                if updated != 1:
                    raise SnapshotError(409, "snapshot_version_conflict")
            connection.execute(
                """INSERT INTO dw_security_audit
                   (installation_id, action, outcome, http_status, request_id)
                   VALUES (%s, 'snapshot_promote', 'created', 201, NULL)""",
                (installation_id,),
            )
    except IntegrityError as exc:
        raise SnapshotError(exc.status_code, exc.code) from None
    except EncryptionError:
        raise SnapshotError(503, "snapshot_encryption_failed") from None
    return {
        "snapshot_id": str(snapshot_id),
        "snapshot_version": snapshot_version,
        "covered_server_sequence": covered_server_sequence,
        "previous_snapshot_id": str(previous_snapshot_id) if previous_snapshot_id else None,
        "payload_digest": encrypted.payload_digest,
    }


def load_latest_snapshot(connection: Connection, *, owner_id: str,
                         installation_id: str,
                         keyring: EncryptionKeyring) -> dict[str, Any] | None:
    try:
        with connection.transaction():
            actor = connection.execute(
                """SELECT status FROM dw_installations
                   WHERE installation_id=%s AND owner_id=%s FOR UPDATE""",
                (installation_id, owner_id),
            ).fetchone()
            if actor is None or actor[0] != "active":
                raise SnapshotError(403, "installation_scope_mismatch")
            row = connection.execute(
                """SELECT h.snapshot_id, h.snapshot_version, h.covered_server_sequence,
                          s.schema_version, s.payload_ciphertext, s.payload_nonce,
                          s.encryption_key_id, s.payload_digest,
                          s.tombstone_through_server_sequence
                   FROM dw_snapshot_heads h
                   JOIN dw_memory_snapshots s
                     ON s.snapshot_id=h.snapshot_id
                    AND s.installation_id=h.installation_id
                    AND s.owner_id=h.owner_id
                   WHERE h.installation_id=%s AND h.owner_id=%s""",
                (installation_id, owner_id),
            ).fetchone()
            if row is None:
                return None
            (snapshot_id, version, covered, schema_version, ciphertext,
             nonce, key_id, digest, snapshot_tombstone_cutoff) = row
            current_tombstone_cutoff = tombstone_cutoff(connection, owner_id)
            if int(snapshot_tombstone_cutoff) != current_tombstone_cutoff:
                raise SnapshotError(410, "snapshot_tombstone_cutoff_changed")
            if int(covered) <= current_tombstone_cutoff:
                raise SnapshotError(410, "snapshot_covered_by_tombstone")
            if int(schema_version) != CURRENT_SCHEMA_VERSION:
                raise SnapshotError(409, "unsupported_snapshot_schema")
            chain = verify_event_chain(
                connection, owner_id=owner_id, installation_id=installation_id,
                through_server_sequence=int(covered),
            )
            if chain["last_server_sequence"] != int(covered):
                raise SnapshotError(503, "snapshot_event_chain_incomplete")
            aad = {
                "snapshot_id": str(snapshot_id),
                "installation_id": installation_id,
                "owner_id": owner_id,
                "schema_version": int(schema_version),
                "covered_server_sequence": int(covered),
                "snapshot_version": int(version),
                "tombstone_through_server_sequence": int(snapshot_tombstone_cutoff),
            }
            payload = keyring.decrypt(bytes(ciphertext), bytes(nonce), key_id, aad, digest)
            marker = payload.get("tombstone_through_server_sequence")
            if (isinstance(marker, bool) or not isinstance(marker, int)
                    or marker != int(snapshot_tombstone_cutoff)):
                raise SnapshotError(503, "snapshot_tombstone_marker_mismatch")
    except IntegrityError as exc:
        raise SnapshotError(exc.status_code, exc.code) from None
    except EncryptionError:
        raise SnapshotError(503, "snapshot_integrity_failure") from None
    return {
        "snapshot_id": str(snapshot_id),
        "snapshot_version": int(version),
        "covered_server_sequence": int(covered),
        "payload": payload,
    }
