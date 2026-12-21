"""Gateway HMAC verification and PostgreSQL replay protection."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Mapping
from uuid import UUID, uuid4

from psycopg import Connection


class GatewayAuthError(ValueError):
    def __init__(self, status_code: int, code: str):
        super().__init__(code)
        self.status_code = status_code
        self.code = code


@dataclass(frozen=True)
class GatewayIdentity:
    installation_id: str
    key_id: str
    nonce: UUID
    issued_at: int


@dataclass(frozen=True)
class AuthenticatedInstallation:
    installation_id: str
    owner_id: str
    key_id: str


def parse_gateway_keyring(raw_json: str | None) -> dict[str, bytes]:
    if not raw_json or len(raw_json) > 16_384:
        raise GatewayAuthError(503, "gateway_keyring_unavailable")
    try:
        parsed = json.loads(raw_json)
    except (TypeError, ValueError) as exc:
        raise GatewayAuthError(503, "gateway_keyring_invalid") from exc
    if not isinstance(parsed, dict) or not 1 <= len(parsed) <= 4:
        raise GatewayAuthError(503, "gateway_keyring_invalid")
    result: dict[str, bytes] = {}
    for key_id, secret in parsed.items():
        if (
            not isinstance(key_id, str)
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", key_id)
            or not isinstance(secret, str)
            or len(secret.encode("utf-8")) < 32
            or re.search(r"(replace[-_ ]?with|change[-_ ]?me|placeholder|test[-_ ]?only|example)", secret, re.I)
        ):
            raise GatewayAuthError(503, "gateway_keyring_invalid")
        result[key_id] = secret.encode("utf-8")
    return result


def canonical_gateway_request(
    *,
    method: str,
    path_and_query: str,
    timestamp: str,
    nonce: str,
    body_digest: str,
    installation_id: str,
    key_id: str,
) -> str:
    return "\n".join((
        method.upper(),
        path_and_query,
        timestamp,
        nonce,
        body_digest,
        installation_id,
        key_id,
    ))


def _get_header(headers: Mapping[str, str], name: str) -> str | None:
    value = headers.get(name)
    if value is None:
        value = headers.get(name.lower())
    if value is None:
        value = headers.get(name.title())
    return value


def verify_gateway_signature(
    method: str,
    path_and_query: str,
    headers: Mapping[str, str],
    body: bytes,
    keyring: Mapping[str, bytes],
    *,
    now_seconds: int | None = None,
    max_skew_seconds: int = 300,
) -> GatewayIdentity:
    installation_id = _get_header(headers, "x-dw-installation-id")
    key_id = _get_header(headers, "x-dw-gateway-key-id")
    timestamp = _get_header(headers, "x-dw-gateway-timestamp")
    nonce_text = _get_header(headers, "x-dw-gateway-nonce")
    body_digest = _get_header(headers, "x-dw-body-sha256")
    signature = _get_header(headers, "x-dw-gateway-signature")
    if not all((installation_id, key_id, timestamp, nonce_text, body_digest, signature)):
        raise GatewayAuthError(401, "gateway_auth_invalid")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation_id):
        raise GatewayAuthError(401, "gateway_auth_invalid")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", key_id):
        raise GatewayAuthError(401, "gateway_auth_invalid")
    if not re.fullmatch(r"[0-9]{1,12}", timestamp):
        raise GatewayAuthError(401, "gateway_auth_invalid")
    if not re.fullmatch(r"[0-9a-f]{64}", body_digest) or not re.fullmatch(r"[0-9a-f]{64}", signature):
        raise GatewayAuthError(401, "gateway_auth_invalid")
    try:
        nonce = UUID(nonce_text)
    except (ValueError, TypeError, AttributeError) as exc:
        raise GatewayAuthError(401, "gateway_auth_invalid") from exc
    if str(nonce) != nonce_text:
        raise GatewayAuthError(401, "gateway_auth_invalid")
    issued_at = int(timestamp)
    current = int(time.time()) if now_seconds is None else now_seconds
    if isinstance(max_skew_seconds, bool) or not isinstance(max_skew_seconds, int) or max_skew_seconds < 1:
        raise GatewayAuthError(500, "gateway_clock_policy_invalid")
    if abs(current - issued_at) > max_skew_seconds:
        raise GatewayAuthError(401, "gateway_timestamp_stale")
    secret = keyring.get(key_id)
    if secret is None:
        raise GatewayAuthError(401, "gateway_key_id_unknown")
    expected_body_digest = hashlib.sha256(body).hexdigest()
    if not hmac.compare_digest(expected_body_digest, body_digest):
        raise GatewayAuthError(401, "gateway_body_digest_mismatch")
    canonical = canonical_gateway_request(
        method=method,
        path_and_query=path_and_query,
        timestamp=timestamp,
        nonce=nonce_text,
        body_digest=body_digest,
        installation_id=installation_id,
        key_id=key_id,
    )
    expected_signature = hmac.new(secret, canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_signature, signature):
        raise GatewayAuthError(401, "gateway_signature_invalid")
    return GatewayIdentity(installation_id, key_id, nonce, issued_at)


def authenticate_gateway_request(
    connection: Connection,
    method: str,
    path_and_query: str,
    headers: Mapping[str, str],
    body: bytes,
    keyring: Mapping[str, bytes],
    *,
    now_seconds: int | None = None,
) -> AuthenticatedInstallation:
    identity = verify_gateway_signature(
        method,
        path_and_query,
        headers,
        body,
        keyring,
        now_seconds=now_seconds,
    )
    issued_at = datetime.fromtimestamp(identity.issued_at, tz=timezone.utc)
    expires_at = issued_at + timedelta(seconds=600)
    with connection.transaction():
        installation = connection.execute(
            """SELECT owner_id, status FROM dw_installations
               WHERE installation_id=%s FOR UPDATE""",
            (identity.installation_id,),
        ).fetchone()
        if installation is None or installation[1] != "active":
            raise GatewayAuthError(403, "installation_not_active")
        inserted = connection.execute(
            """INSERT INTO dw_gateway_nonces
               (installation_id, nonce, gateway_key_id, issued_at, expires_at)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (installation_id, nonce) DO NOTHING
               RETURNING nonce""",
            (identity.installation_id, identity.nonce, identity.key_id, issued_at, expires_at),
        ).fetchone()
        if inserted is None:
            raise GatewayAuthError(409, "gateway_nonce_replayed")
        connection.execute(
            "UPDATE dw_installations SET last_seen_at=NOW() WHERE installation_id=%s",
            (identity.installation_id,),
        )
        connection.execute(
            """INSERT INTO dw_security_audit
               (installation_id, action, outcome, http_status, request_id, gateway_key_id)
               VALUES (%s, 'gateway_auth', 'accepted', 200, %s, %s)""",
            (identity.installation_id, uuid4(), identity.key_id),
        )
    return AuthenticatedInstallation(identity.installation_id, installation[0], identity.key_id)
