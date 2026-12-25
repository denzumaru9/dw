import hashlib
import hmac
import json
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from dw_engine.memory_sync_client import (
    MemorySyncClient,
    SyncClientError,
    SyncHTTPError,
    _NoRedirectHandler,
)
from dw_engine.memory_sync_contracts import create_event_envelope


class MemorySyncClientTests(unittest.TestCase):
    def setUp(self):
        self.event = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000030",
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-30", "status": "completed"},
        )
        self.calls = []
        self.responses = []

        def transport(method, url, headers, body, timeout):
            self.calls.append((method, url, headers, body, timeout))
            item = self.responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        self.transport = transport
        self.client = MemorySyncClient(
            "https://dw-gateway.example",
            "installation-secret-012345678901234567890123",
            transport=self.transport,
            sleep=lambda delay: None,
            jitter=lambda maximum: maximum / 2,
            installation_id="install-01",
        )

    def response(self, value, status=200):
        return status, json.dumps(value).encode("utf-8")

    def test_shared_hmac_fixture_matches_worker_contract(self):
        fixture_path = Path(__file__).parent / "fixtures" / "dw_gateway_signature.json"
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        calls = []

        def transport(method, url, headers, body, timeout):
            calls.append((method, url, headers, body, timeout))
            return 200, b"{}"

        client = MemorySyncClient(
            "https://dw-gateway.example",
            fixture["secret"],
            transport=transport,
            installation_id=fixture["installation_id"],
        )
        with patch("dw_engine.memory_sync_client.time.time", return_value=int(fixture["timestamp"])):
            with patch(
                "dw_engine.memory_sync_client.uuid.uuid4",
                return_value=uuid.UUID(fixture["nonce"]),
            ):
                client._request_json("GET", "/v1/memory/events", query={"after": 0, "limit": 50})

        self.assertEqual(1, len(calls))
        parsed = urlsplit(calls[0][1])
        self.assertEqual(fixture["path_and_query"], parsed.path + "?" + parsed.query)
        self.assertEqual(fixture["body_digest"], calls[0][2]["X-DW-Body-SHA256"])
        self.assertEqual(fixture["signature"], calls[0][2]["X-DW-Gateway-Signature"])

    def test_rejects_non_https_and_missing_credentials(self):
        with self.assertRaises(SyncClientError):
            MemorySyncClient("http://dw-gateway.example", "installation-secret-012345678901234567890123")
        with self.assertRaises(SyncClientError):
            MemorySyncClient("https://dw-gateway.example", "")

    def test_rejects_invalid_ports_and_traversal_in_gateway_origin(self):
        with self.assertRaises(SyncClientError):
            MemorySyncClient("https://dw-gateway.example:99999", "installation-secret-012345678901234567890123")
        with self.assertRaises(SyncClientError):
            MemorySyncClient("https://dw-gateway.example/base/../other", "installation-secret-012345678901234567890123")

    def test_rejects_credentials_with_header_injection_characters(self):
        with self.assertRaises(SyncClientError):
            MemorySyncClient("https://dw-gateway.example", "valid-token\nInjected: yes")

    def test_requests_are_signed_with_installation_scoped_hmac(self):
        self.responses.append(self.response({
            "schema_version": 1,
            "tombstone_through_server_sequence": 0,
            "last_accepted_local_sequence": 0,
            "last_delivered_server_sequence": 0,
        }))
        self.client.sync_state()
        method, url, headers, body, _timeout = self.calls[-1]
        parsed = urlsplit(url)
        path_and_query = parsed.path + (("?" + parsed.query) if parsed.query else "")
        body_digest = hashlib.sha256(body or b"").hexdigest()
        key_id = "installation-v1"
        canonical = "\n".join((
            method.upper(),
            path_and_query,
            headers["X-DW-Gateway-Timestamp"],
            headers["X-DW-Gateway-Nonce"],
            body_digest,
            "install-01",
            key_id,
        ))
        expected = hmac.new(
            "installation-secret-012345678901234567890123".encode("utf-8"),
            canonical.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        self.assertEqual(headers["User-Agent"], "DW-MemorySyncClient/1.0")
        self.assertEqual(headers["X-DW-Installation-ID"], "install-01")
        self.assertEqual(headers["X-DW-Gateway-Key-ID"], key_id)
        self.assertEqual(headers["X-DW-Body-SHA256"], body_digest)
        self.assertEqual(headers["X-DW-Gateway-Signature"], expected)

    def test_terminal_inference_uses_signed_gateway_endpoint_once(self):
        self.responses.append(self.response({"text": "fallback answer", "model": "@cf/model"}))
        result = self.client.terminal_inference("prompt", max_tokens=700, temperature=0.1)
        self.assertEqual(result, {"text": "fallback answer", "model": "@cf/model"})
        self.assertEqual(1, len(self.calls))
        method, url, headers, body, _timeout = self.calls[0]
        self.assertEqual("POST", method)
        self.assertTrue(url.endswith("/v1/terminal/inference"))
        self.assertEqual("Bearer installation-secret-012345678901234567890123", headers["Authorization"])
        self.assertEqual({"prompt": "prompt", "max_tokens": 700, "temperature": 0.1}, json.loads(body))

    def test_terminal_inference_rejects_invalid_response(self):
        self.responses.append(self.response({"text": "", "model": "@cf/model"}))
        with self.assertRaises(SyncClientError):
            self.client.terminal_inference("prompt")

    def test_sync_state_rejects_unknown_schema_version(self):
        self.responses.append(self.response({
            "schema_version": 99,
            "tombstone_through_server_sequence": 0,
        }))
        with self.assertRaises(SyncClientError):
            self.client.sync_state()

    def test_sync_state_accepts_current_schema_and_zero_cutoff(self):
        self.responses.append(self.response({
            "schema_version": 1,
            "tombstone_through_server_sequence": 0,
            "last_accepted_local_sequence": 0,
            "last_delivered_server_sequence": 0,
        }))
        result = self.client.sync_state()
        self.assertEqual(1, result["schema_version"])
        self.assertEqual(0, result["tombstone_through_server_sequence"])

    def test_sync_state_requires_a_valid_tombstone_cutoff(self):
        for cutoff in (-1, True, "0", None):
            self.responses[:] = [self.response({
                "schema_version": 1,
                "tombstone_through_server_sequence": cutoff,
            })]
            with self.subTest(cutoff=cutoff), self.assertRaises(SyncClientError):
                self.client.sync_state()

    def test_upload_preserves_event_identity_and_sends_bearer_auth(self):
        self.responses.append(self.response({
            "accepted": [{
                "event_id": self.event["event_id"],
                "server_sequence": 12,
            }],
            "rejected": [],
        }))
        result = self.client.upload_batch([self.event])
        self.assertEqual([{
            "event_id": self.event["event_id"],
            "server_sequence": 12,
        }], result["accepted"])
        method, url, headers, body, timeout = self.calls[0]
        self.assertEqual("POST", method)
        self.assertTrue(url.endswith("/v1/memory/events:batch"))
        self.assertEqual("Bearer installation-secret-012345678901234567890123", headers["Authorization"])
        self.assertEqual(self.event["event_id"], json.loads(body)["events"][0]["event_id"])
        self.assertGreater(timeout, 0)

    def test_upload_accepts_native_service_acknowledgement_shape(self):
        self.responses.append(self.response({
            "accepted": [{
                "event_id": self.event["event_id"],
                "server_sequence": 15,
                "duplicate": True,
            }],
            "last_accepted_local_sequence": 1,
        }))
        result = self.client.upload_batch([self.event])
        self.assertEqual([{
            "event_id": self.event["event_id"],
            "server_sequence": 15,
        }], result["accepted"])
        self.assertEqual([], result["rejected"])

    def test_upload_rejects_non_boolean_duplicate_marker(self):
        self.responses.append(self.response({
            "accepted": [{
                "event_id": self.event["event_id"],
                "server_sequence": 16,
                "duplicate": "true",
            }],
            "last_accepted_local_sequence": 1,
        }))
        with self.assertRaises(SyncClientError):
            self.client.upload_batch([self.event])

    def test_retries_transient_http_failures_with_a_bounded_attempt_count(self):
        self.responses.extend([
            self.response({"error": "temporary"}, 503),
            self.response({"error": "temporary"}, 503),
            self.response({"accepted": [{
                "event_id": self.event["event_id"],
                "server_sequence": 13,
            }], "rejected": []}),
        ])
        result = self.client.upload_batch([self.event])
        self.assertEqual(self.event["event_id"], result["accepted"][0]["event_id"])
        self.assertEqual(3, len(self.calls))

    def test_does_not_retry_authorization_or_conflict_errors(self):
        for status in (401, 403, 409):
            self.calls.clear()
            self.responses[:] = [self.response({"error": "denied"}, status)]
            with self.subTest(status=status), self.assertRaises(SyncHTTPError):
                self.client.upload_batch([self.event])
            self.assertEqual(1, len(self.calls))

    def test_http_error_exposes_only_allowlisted_code_and_request_id(self):
        self.responses.append((
            403,
            json.dumps({"error": "installation_revoked", "detail": "must not be exposed"}).encode("utf-8"),
            {
                "x-request-id": "req-abc123",
                "cf-ray": "0123456789abcdef-SIN",
                "server": "cloudflare",
                "content-type": "text/html; charset=UTF-8",
                "cf-mitigated": "challenge",
                "set-cookie": "private=value",
            },
        ))
        with self.assertRaises(SyncHTTPError) as caught:
            self.client.load_task_ledger_snapshot()
        self.assertEqual(403, caught.exception.status_code)
        self.assertEqual("GET", caught.exception.request_method)
        self.assertEqual("/v1/memory/snapshots/latest", caught.exception.request_path)
        self.assertEqual("installation_revoked", caught.exception.error_code)
        self.assertEqual("req-abc123", caught.exception.request_id)
        self.assertEqual("0123456789abcdef-SIN", caught.exception.edge_ray)
        self.assertEqual("cloudflare", caught.exception.server)
        self.assertEqual("text/html", caught.exception.content_type)
        self.assertTrue(caught.exception.cf_mitigated)
        self.assertNotIn("must not be exposed", str(caught.exception))
        self.assertNotIn("private=value", str(caught.exception))

    def test_http_error_ignores_untrusted_error_codes_and_request_ids(self):
        self.responses.append((
            403,
            json.dumps({"error": "Bearer_secret-value"}).encode("utf-8"),
            {"x-request-id": "secret value"},
        ))
        with self.assertRaises(SyncHTTPError) as caught:
            self.client.load_task_ledger_snapshot()
        self.assertIsNone(caught.exception.error_code)
        self.assertIsNone(caught.exception.request_id)

    def test_upload_rejects_malformed_rejection_event_id(self):
        self.responses.append(self.response({
            "accepted": [],
            "rejected": [{"event_id": [], "code": "invalid"}],
        }))
        with self.assertRaises(SyncClientError):
            self.client.upload_batch([self.event])

    def test_download_default_limit_matches_gateway_contract(self):
        self.responses.append(self.response({
            "events": [],
            "next_cursor": 0,
            "has_more": False,
            "tombstone_through_server_sequence": 0,
        }))
        self.client.fetch_events(after=0)
        self.assertIn("limit=50", self.calls[0][1])

    def test_download_page_rejects_limits_above_gateway_contract(self):
        with self.assertRaises(ValueError):
            self.client.fetch_events(after=0, limit=51)
        self.assertEqual([], self.calls)

    def test_download_page_validates_order_and_cursor(self):
        self.responses.append(self.response({
            "events": [{"server_sequence": 8, "envelope": self.event}],
            "next_cursor": 8,
            "has_more": False,
            "tombstone_through_server_sequence": 0,
        }))
        result = self.client.fetch_events(after=7, limit=50)
        self.assertEqual(8, result["next_cursor"])
        self.assertEqual(self.event, result["events"][0]["envelope"])
        self.assertIn("after=7", self.calls[0][1])

    def test_download_accepts_service_event_chain_metadata(self):
        self.responses.append(self.response({
            "events": [{
                "server_sequence": 8,
                "envelope": self.event,
                "previous_event_digest": "0" * 64,
                "event_digest": "1" * 64,
            }],
            "next_cursor": 8,
            "has_more": False,
            "tombstone_through_server_sequence": 0,
        }))
        result = self.client.fetch_events(after=7, limit=50)
        self.assertEqual(8, result["events"][0]["server_sequence"])
        self.assertEqual(self.event, result["events"][0]["envelope"])

    def test_empty_download_page_exposes_tombstone_cursor_without_hiding_it(self):
        self.responses.append(self.response({
            "events": [],
            "next_cursor": 12,
            "has_more": False,
            "tombstone_through_server_sequence": 12,
        }))
        result = self.client.fetch_events(after=0, limit=50)
        self.assertEqual(12, result["next_cursor"])
        self.assertEqual(12, result["tombstone_through_server_sequence"])

    def test_download_page_passes_unknown_schema_to_quarantine_layer(self):
        unknown = dict(self.event, schema_version=2)
        self.responses.append(self.response({
            "events": [{"server_sequence": 9, "envelope": unknown}],
            "next_cursor": 9,
            "has_more": False,
            "tombstone_through_server_sequence": 0,
        }))
        result = self.client.fetch_events(after=8, limit=10)
        self.assertEqual(2, result["events"][0]["envelope"]["schema_version"])

    def test_download_page_rejects_cursor_mismatch(self):
        self.responses.append(self.response({
            "events": [{"server_sequence": 8, "envelope": self.event}],
            "next_cursor": 9,
            "has_more": False,
            "tombstone_through_server_sequence": 0,
        }))
        with self.assertRaises(SyncClientError):
            self.client.fetch_events(after=7, limit=50)

    def test_retries_network_timeouts_but_response_size_is_bounded(self):
        self.responses.extend([
            TimeoutError("timeout"),
            self.response({"accepted": [{
                "event_id": self.event["event_id"],
                "server_sequence": 14,
            }], "rejected": []}),
        ])
        self.client.upload_batch([self.event])
        self.assertEqual(2, len(self.calls))

        self.responses.append((200, b"x" * (self.client.MAX_RESPONSE_BYTES + 1)))
        with self.assertRaises(SyncClientError):
            self.client.fetch_events(after=0, limit=10)

    def test_redirects_are_not_followed(self):
        handler = _NoRedirectHandler()
        self.assertIsNone(handler.redirect_request(None, None, 302, "Found", {}, None))


if __name__ == "__main__":
    unittest.main()
