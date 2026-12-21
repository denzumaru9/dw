import hashlib
import hmac
import json
import os
import unittest
from uuid import uuid4

from dw_memory_service.db import apply_migrations, connect_database
from dw_memory_service.gateway_auth import (
    GatewayAuthError,
    authenticate_gateway_request,
    canonical_gateway_request,
    parse_gateway_keyring,
    verify_gateway_signature,
)


KEY_V1 = "unit-test-gateway-key-v1-not-for-production-0123456789"
KEY_V2 = "unit-test-gateway-key-v2-not-for-production-0123456789"


def signed_headers(*, secret=KEY_V1, key_id="dw-gateway-v1", method="POST",
                   path="/v1/memory/events:batch", body=b"{}", timestamp=None,
                   nonce=None, installation_id="install-01"):
    timestamp = str(timestamp if timestamp is not None else 1_800_000_000)
    nonce = nonce or str(uuid4())
    body_digest = hashlib.sha256(body).hexdigest()
    canonical = canonical_gateway_request(
        method=method,
        path_and_query=path,
        timestamp=timestamp,
        nonce=nonce,
        body_digest=body_digest,
        installation_id=installation_id,
        key_id=key_id,
    )
    signature = hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    return {
        "X-DW-Installation-ID": installation_id,
        "X-DW-Gateway-Key-ID": key_id,
        "X-DW-Gateway-Timestamp": timestamp,
        "X-DW-Gateway-Nonce": nonce,
        "X-DW-Body-SHA256": body_digest,
        "X-DW-Gateway-Signature": signature,
    }


class GatewaySignatureTests(unittest.TestCase):
    def setUp(self):
        self.keyring = parse_gateway_keyring(json.dumps({
            "dw-gateway-v1": KEY_V1,
            "dw-gateway-v2": KEY_V2,
        }))

    def test_matches_the_cloudflare_worker_hmac_fixture(self):
        headers = {
            "X-DW-Installation-ID": "install-01",
            "X-DW-Gateway-Key-ID": "dw-gateway-v1",
            "X-DW-Gateway-Timestamp": "1800000000",
            "X-DW-Gateway-Nonce": "00000000-0000-4000-8000-000000000201",
            "X-DW-Body-SHA256": "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
            "X-DW-Gateway-Signature": "c9e4e6c3ff9220def8d4533d610bf5ca7b61aba7b27f0549b6531c3830668559",
        }
        identity = verify_gateway_signature(
            "POST", "/v1/memory/events:batch", headers, b"{}",
            {"dw-gateway-v1": KEY_V1.encode("utf-8")},
            now_seconds=1_800_000_000,
        )
        self.assertEqual(identity.installation_id, "install-01")
        self.assertEqual(identity.key_id, "dw-gateway-v1")

    def test_accepts_valid_worker_signature_and_key_rotation_overlap(self):
        for key_id, secret in (("dw-gateway-v1", KEY_V1), ("dw-gateway-v2", KEY_V2)):
            with self.subTest(key_id=key_id):
                headers = signed_headers(secret=secret, key_id=key_id)
                identity = verify_gateway_signature(
                    "POST", "/v1/memory/events:batch", headers, b"{}", self.keyring,
                    now_seconds=1_800_000_000,
                )
                self.assertEqual(identity.installation_id, "install-01")
                self.assertEqual(identity.key_id, key_id)

    def test_rejects_tampered_body_signature_nonce_and_unknown_key(self):
        headers = signed_headers()
        with self.assertRaises(GatewayAuthError):
            verify_gateway_signature("POST", "/v1/memory/events:batch", headers, b"changed", self.keyring, now_seconds=1_800_000_000)
        changed = dict(headers, **{"X-DW-Gateway-Signature": "0" * 64})
        with self.assertRaises(GatewayAuthError):
            verify_gateway_signature("POST", "/v1/memory/events:batch", changed, b"{}", self.keyring, now_seconds=1_800_000_000)
        changed_nonce = dict(headers, **{"X-DW-Gateway-Nonce": str(uuid4())})
        with self.assertRaises(GatewayAuthError):
            verify_gateway_signature("POST", "/v1/memory/events:batch", changed_nonce, b"{}", self.keyring, now_seconds=1_800_000_000)
        unknown = signed_headers(key_id="dw-gateway-v3")
        with self.assertRaises(GatewayAuthError):
            verify_gateway_signature("POST", "/v1/memory/events:batch", unknown, b"{}", self.keyring, now_seconds=1_800_000_000)

    def test_rejects_stale_future_and_malformed_timestamps_or_nonces(self):
        for timestamp in (1_799_999_000, 1_800_001_000, "not-a-time"):
            with self.subTest(timestamp=timestamp):
                headers = signed_headers(timestamp=timestamp)
                with self.assertRaises(GatewayAuthError):
                    verify_gateway_signature("POST", "/v1/memory/events:batch", headers, b"{}", self.keyring, now_seconds=1_800_000_000)
        headers = signed_headers(nonce="not-a-uuid")
        with self.assertRaises(GatewayAuthError):
            verify_gateway_signature("POST", "/v1/memory/events:batch", headers, b"{}", self.keyring, now_seconds=1_800_000_000)

    def test_keyring_rejects_missing_placeholder_or_weak_keys(self):
        for raw in (None, "{}", '{"dw-gateway-v1":"short"}',
                    '{"dw-gateway-v1":"replace-with-a-real-secret-long-enough"}'):
            with self.subTest(raw=raw), self.assertRaises(GatewayAuthError):
                parse_gateway_keyring(raw)


class GatewayNonceDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            raise unittest.SkipTest("DATABASE_URL is required for PostgreSQL gateway auth tests.")
        cls.database_url = database_url
        with connect_database(database_url) as connection:
            apply_migrations(connection)

    def setUp(self):
        self.connection = connect_database(self.database_url)
        self.connection.execute(
            """TRUNCATE TABLE dw_security_audit, dw_integrity_checkpoints,
               dw_memory_snapshots, dw_sync_cursors, dw_memory_events,
               dw_gateway_nonces, dw_installations RESTART IDENTITY CASCADE"""
        )
        self.connection.execute(
            """INSERT INTO dw_installations
               (installation_id, owner_id, token_sha256, status)
               VALUES ('install-01', 'owner-01', %s, 'active')""",
            ("a" * 64,),
        )
        self.connection.commit()
        self.keyring = parse_gateway_keyring(json.dumps({"dw-gateway-v1": KEY_V1}))

    def tearDown(self):
        self.connection.close()

    def test_nonce_is_atomically_claimed_and_replay_is_rejected(self):
        headers = signed_headers()
        identity = authenticate_gateway_request(
            self.connection, "POST", "/v1/memory/events:batch", headers, b"{}",
            self.keyring, now_seconds=1_800_000_000,
        )
        self.assertEqual(identity.owner_id, "owner-01")
        with self.assertRaises(GatewayAuthError) as caught:
            authenticate_gateway_request(
                self.connection, "POST", "/v1/memory/events:batch", headers, b"{}",
                self.keyring, now_seconds=1_800_000_000,
            )
        self.assertEqual(caught.exception.status_code, 409)
        self.assertEqual(
            1,
            self.connection.execute("SELECT COUNT(*) FROM dw_gateway_nonces").fetchone()[0],
        )

    def test_revoked_or_unknown_installations_are_rejected(self):
        headers = signed_headers()
        self.connection.execute(
            "UPDATE dw_installations SET status='revoked', revoked_at=NOW() WHERE installation_id='install-01'"
        )
        self.connection.commit()
        with self.assertRaises(GatewayAuthError) as caught:
            authenticate_gateway_request(
                self.connection, "POST", "/v1/memory/events:batch", headers, b"{}",
                self.keyring, now_seconds=1_800_000_000,
            )
        self.assertEqual(caught.exception.status_code, 403)
        unknown = signed_headers(installation_id="install-02")
        with self.assertRaises(GatewayAuthError) as caught_unknown:
            authenticate_gateway_request(
                self.connection, "POST", "/v1/memory/events:batch", unknown, b"{}",
                self.keyring, now_seconds=1_800_000_000,
            )
        self.assertEqual(caught_unknown.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
