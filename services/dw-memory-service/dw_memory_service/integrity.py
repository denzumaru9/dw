"""Hash-chain verification and append-only integrity checkpoints."""
from __future__ import annotations

import hashlib
import hmac
from typing import Any
from psycopg import Connection

from .contracts import canonical_json
from .events import ZERO_DIGEST, _server_event_digest


class IntegrityError(ValueError):
    def __init__(self, status_code: int, code: str):
        super().__init__(code)
        self.status_code = status_code
        self.code = code


def _installation_is_active(connection: Connection, owner_id: str,
                            installation_id: str) -> bool:
    row = connection.execute(
        """SELECT status FROM dw_installations
           WHERE installation_id=%s AND owner_id=%s""",
        (installation_id, owner_id),
    ).fetchone()
    return row is not None and row[0] == "active"


def verify_event_chain(connection: Connection, *, owner_id: str,
                       installation_id: str,
                       through_server_sequence: int) -> dict[str, Any]:
    if (isinstance(through_server_sequence, bool)
            or not isinstance(through_server_sequence, int)
            or through_server_sequence < 0):
        raise IntegrityError(400, "invalid_integrity_cursor")
    if not _installation_is_active(connection, owner_id, installation_id):
        raise IntegrityError(403, "installation_scope_mismatch")

    rows = connection.execute(
        """SELECT server_sequence, local_sequence, event_type, schema_version,
                  payload_digest, client_event_digest, previous_event_digest, event_digest
           FROM dw_memory_events
           WHERE owner_id=%s AND installation_id=%s AND server_sequence<=%s
           ORDER BY local_sequence ASC""",
        (owner_id, installation_id, through_server_sequence),
    ).fetchall()

    expected_sequence = 1
    previous_digest = ZERO_DIGEST
    first_server_sequence = 0
    last_server_sequence = 0
    for row in rows:
        (server_sequence, local_sequence, event_type, schema_version,
         payload_digest, client_digest, stored_previous, stored_digest) = row
        if int(local_sequence) != expected_sequence:
            raise IntegrityError(503, "event_chain_sequence_gap")
        if not hmac.compare_digest(stored_previous, previous_digest):
            raise IntegrityError(503, "event_chain_previous_digest_mismatch")
        expected_digest = _server_event_digest(
            client_digest=client_digest,
            payload_digest=payload_digest,
            previous_digest=stored_previous,
            installation_id=installation_id,
            local_sequence=int(local_sequence),
            event_type=event_type,
            schema_version=int(schema_version),
        )
        if not hmac.compare_digest(stored_digest, expected_digest):
            raise IntegrityError(503, "event_chain_digest_mismatch")
        if first_server_sequence == 0:
            first_server_sequence = int(server_sequence)
        last_server_sequence = int(server_sequence)
        previous_digest = stored_digest
        expected_sequence += 1

    if through_server_sequence and rows and last_server_sequence != through_server_sequence:
        raise IntegrityError(409, "integrity_cursor_not_on_installation_event")
    if through_server_sequence and not rows:
        raise IntegrityError(409, "integrity_cursor_has_no_events")
    return {
        "event_count": len(rows),
        "first_server_sequence": first_server_sequence,
        "last_server_sequence": last_server_sequence,
        "chain_digest": previous_digest,
    }


def _range_digest(connection: Connection, *, owner_id: str,
                  installation_id: str, first_server_sequence: int,
                  last_server_sequence: int) -> str:
    rows = connection.execute(
        """SELECT server_sequence, local_sequence, event_digest
           FROM dw_memory_events
           WHERE owner_id=%s AND installation_id=%s
             AND server_sequence BETWEEN %s AND %s
           ORDER BY local_sequence ASC""",
        (owner_id, installation_id, first_server_sequence, last_server_sequence),
    ).fetchall()
    if not rows or int(rows[0][0]) != first_server_sequence or int(rows[-1][0]) != last_server_sequence:
        raise IntegrityError(409, "checkpoint_range_unavailable")
    expected_local = int(rows[0][1])
    for row in rows:
        if int(row[1]) != expected_local:
            raise IntegrityError(503, "checkpoint_sequence_gap")
        expected_local += 1
    material = [row[2] for row in rows]
    return hashlib.sha256(canonical_json(material).encode("utf-8")).hexdigest()


def create_integrity_checkpoint(connection: Connection, *, owner_id: str,
                                installation_id: str,
                                first_server_sequence: int,
                                last_server_sequence: int) -> dict[str, Any]:
    if (isinstance(first_server_sequence, bool) or isinstance(last_server_sequence, bool)
            or not isinstance(first_server_sequence, int)
            or not isinstance(last_server_sequence, int)
            or first_server_sequence < 1 or last_server_sequence < first_server_sequence):
        raise IntegrityError(400, "invalid_checkpoint_range")
    with connection.transaction():
        if not _installation_is_active(connection, owner_id, installation_id):
            raise IntegrityError(403, "installation_scope_mismatch")
        verify_event_chain(
            connection, owner_id=owner_id, installation_id=installation_id,
            through_server_sequence=last_server_sequence,
        )
        digest = _range_digest(
            connection, owner_id=owner_id, installation_id=installation_id,
            first_server_sequence=first_server_sequence,
            last_server_sequence=last_server_sequence,
        )
        inserted = connection.execute(
            """INSERT INTO dw_integrity_checkpoints
               (owner_id, installation_id, first_server_sequence,
                last_server_sequence, chain_digest)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (installation_id, last_server_sequence) DO NOTHING
               RETURNING checkpoint_id""",
            (owner_id, installation_id, first_server_sequence, last_server_sequence, digest),
        ).fetchone()
        if inserted is None:
            existing = connection.execute(
                """SELECT checkpoint_id, owner_id, first_server_sequence, chain_digest
                   FROM dw_integrity_checkpoints
                   WHERE installation_id=%s AND last_server_sequence=%s""",
                (installation_id, last_server_sequence),
            ).fetchone()
            if (existing is None or existing[1] != owner_id
                    or int(existing[2]) != first_server_sequence
                    or not hmac.compare_digest(existing[3], digest)):
                raise IntegrityError(409, "checkpoint_conflict")
            checkpoint_id = int(existing[0])
        else:
            checkpoint_id = int(inserted[0])
            connection.execute(
                """INSERT INTO dw_security_audit
                   (installation_id, action, outcome, http_status, request_id)
                   VALUES (%s, 'integrity_checkpoint', 'created', 201, NULL)""",
                (installation_id,),
            )
    return {
        "checkpoint_id": checkpoint_id,
        "first_server_sequence": first_server_sequence,
        "last_server_sequence": last_server_sequence,
        "chain_digest": digest,
    }


def verify_integrity_checkpoint(connection: Connection, *, owner_id: str,
                                installation_id: str,
                                checkpoint_id: int) -> dict[str, Any]:
    row = connection.execute(
        """SELECT first_server_sequence, last_server_sequence, chain_digest
           FROM dw_integrity_checkpoints
           WHERE checkpoint_id=%s AND owner_id=%s AND installation_id=%s""",
        (checkpoint_id, owner_id, installation_id),
    ).fetchone()
    if row is None:
        raise IntegrityError(404, "checkpoint_not_found")
    first, last, expected = int(row[0]), int(row[1]), row[2]
    verify_event_chain(
        connection, owner_id=owner_id, installation_id=installation_id,
        through_server_sequence=last,
    )
    actual = _range_digest(
        connection, owner_id=owner_id, installation_id=installation_id,
        first_server_sequence=first, last_server_sequence=last,
    )
    if not hmac.compare_digest(actual, expected):
        raise IntegrityError(503, "checkpoint_digest_mismatch")
    return {
        "checkpoint_id": checkpoint_id,
        "valid": True,
        "first_server_sequence": first,
        "last_server_sequence": last,
    }
