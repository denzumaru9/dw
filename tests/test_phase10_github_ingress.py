import json
import hashlib
import hmac
import unittest
from unittest.mock import patch

from scripts.phase10_github_ingress import (
    ENVELOPE_PREFIX, BridgeFailure, IngressRejected, gateway_base_url,
    signed_worker_request, validate_event, publish_reply,
)


def make_event():
    envelope = {
        "request_id": "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
        "conversation_id": "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1",
        "text": "Please report DW status.",
    }
    return {
        "action": "created", "repository": {"full_name": "denzumaru9/dw"},
        "issue": {"number": 227},
        "comment": {"id": 987654321, "body": ENVELOPE_PREFIX + json.dumps(envelope),
                    "user": {"id": 91170423, "type": "User"}},
    }


class Phase10GitHubIngressTests(unittest.TestCase):
    def test_accepts_owner_comment(self):
        result = validate_event(make_event())
        self.assertEqual(result["comment_id"], "987654321")
        self.assertEqual(result["text"], "Please report DW status.")

    def test_rejects_non_owner_and_bot(self):
        event = make_event()
        event["comment"]["user"]["id"] = 123
        with self.assertRaisesRegex(IngressRejected, "unauthorized_author"):
            validate_event(event)
        event = make_event()
        event["comment"]["user"]["type"] = "Bot"
        with self.assertRaisesRegex(IngressRejected, "bot_author"):
            validate_event(event)

    def test_rejects_wrong_repo_issue_and_pr(self):
        event = make_event()
        event["repository"]["full_name"] = "attacker/dw"
        with self.assertRaisesRegex(IngressRejected, "wrong_repository"):
            validate_event(event)
        event = make_event()
        event["issue"]["number"] = 228
        with self.assertRaisesRegex(IngressRejected, "wrong_issue"):
            validate_event(event)
        event = make_event()
        event["issue"]["pull_request"] = {"url": "https://api.github.com/example"}
        with self.assertRaisesRegex(IngressRejected, "pull_request_comment"):
            validate_event(event)

    def test_rejects_edits_deletes_and_malformed_envelopes(self):
        for action in ("edited", "deleted"):
            event = make_event()
            event["action"] = action
            with self.subTest(action=action), self.assertRaises(IngressRejected):
                validate_event(event)
        event = make_event()
        event["comment"]["body"] = "plain text"
        with self.assertRaises(IngressRejected):
            validate_event(event)

    def test_rejects_oversized_and_unknown_fields(self):
        event = make_event()
        event["comment"]["body"] = ENVELOPE_PREFIX + json.dumps({
            "request_id": "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
            "conversation_id": "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1",
            "text": "x" * 3501,
        })
        with self.assertRaisesRegex(IngressRejected, "request_too_large"):
            validate_event(event)
        event = make_event()
        event["comment"]["body"] = ENVELOPE_PREFIX + json.dumps({
            "request_id": "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
            "conversation_id": "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1",
            "text": "hello", "extra": "not allowed",
        })
        with self.assertRaisesRegex(IngressRejected, "invalid_envelope_fields"):
            validate_event(event)

    def test_gateway_url_is_pinned(self):
        self.assertEqual(gateway_base_url("https://dw-memory-worker.denzumaru.workers.dev"),
                         "https://dw-memory-worker.denzumaru.workers.dev")
        for url in ("http://dw-memory-worker.denzumaru.workers.dev",
                    "https://example.com",
                    "https://user:pass@dw-memory-worker.denzumaru.workers.dev",
                    "https://dw-memory-worker.denzumaru.workers.dev/path"):
            with self.subTest(url=url), self.assertRaises(BridgeFailure):
                gateway_base_url(url)

    def test_hmac_uses_workers_canonical_request(self):
        captured = {}
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size): return b'{"ok":true}'
        def fake_urlopen(request, timeout):
            captured["request"] = request
            return FakeResponse()
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            result = signed_worker_request(
                "https://dw-memory-worker.denzumaru.workers.dev", "installation_123",
                "x" * 40, "POST", "/v1/terminal/messages",
                {"message_id": "gh-comment-1", "text": "hello"})
        request = captured["request"]
        self.assertEqual(result, {"ok": True})
        digest = hashlib.sha256(request.data).hexdigest()
        self.assertEqual(request.get_header("X-dw-body-sha256"), digest)
        canonical = "\n".join(("POST", "/v1/terminal/messages",
            request.get_header("X-dw-gateway-timestamp"),
            request.get_header("X-dw-gateway-nonce"), digest,
            "installation_123", "installation-v1")).encode()
        expected = hmac.new(("x" * 40).encode(), canonical, hashlib.sha256).hexdigest()
        self.assertEqual(request.get_header("X-dw-gateway-signature"), expected)


    def test_reply_publisher_escapes_untrusted_markup_and_mentions(self):
        calls = []
        def fake_api(method, url, token, payload=None):
            calls.append((method, url, payload))
            if method == "GET":
                return []
            return {"id": 123}
        with patch("scripts.phase10_github_ingress.github_api", side_effect=fake_api):
            publish_reply("987654321", "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
                          '<img src="https://example.invalid/x"> @everyone',
                          "x" * 40)
        self.assertEqual([call[0] for call in calls], ["GET", "POST"])
        body = calls[1][2]["body"]
        self.assertIn("&lt;img", body)
        self.assertNotIn("<img", body)
        self.assertIn("@\u200b" + "everyone", body)

    def test_reply_publisher_scans_later_pages_before_posting(self):
        calls = []
        marker = "<!-- DW-BRIDGE-REPLY:987654321:4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d -->"
        def fake_api(method, url, token, payload=None):
            calls.append((method, url, payload))
            if method == "GET":
                if url.endswith("&page=1"):
                    return [{"body": "older comment"}] * 100
                return [{"body": marker}]
            self.fail("duplicate reply must not be posted")
        with patch("scripts.phase10_github_ingress.github_api", side_effect=fake_api):
            publish_reply("987654321", "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
                          "DW response", "x" * 40)
        self.assertEqual(len(calls), 2)
        self.assertIn("page=2", calls[1][1])


    def test_reply_publisher_blocks_credential_like_output(self):
        with patch("scripts.phase10_github_ingress.github_api") as api:
            with self.assertRaisesRegex(BridgeFailure, "dw_reply_sensitive_output_blocked"):
                publish_reply("987654321", "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
                              "Authorization: Bearer " + "x" * 32, "x" * 40)
            api.assert_not_called()



if __name__ == "__main__":
    unittest.main()
