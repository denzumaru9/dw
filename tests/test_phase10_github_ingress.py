import json
import unittest

from scripts.phase10_github_ingress import ENVELOPE_PREFIX, IngressRejected, validate_event


def make_event():
    envelope = {
        "request_id": "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
        "conversation_id": "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1",
        "text": "Please report DW status.",
    }
    return {
        "action": "created",
        "repository": {"full_name": "denzumaru9/dw"},
        "issue": {"number": 227},
        "comment": {
            "id": 987654321,
            "body": ENVELOPE_PREFIX + json.dumps(envelope),
            "user": {"id": 91170423, "type": "User"},
        },
    }


class Phase10GitHubIngressTests(unittest.TestCase):
    def test_accepts_owner_comment_on_fixed_issue_without_returning_text(self):
        result = validate_event(make_event())
        self.assertEqual(result["status"], "validated_only")
        self.assertEqual(result["comment_id"], "987654321")
        self.assertNotIn("text", result)

    def test_rejects_non_owner(self):
        event = make_event()
        event["comment"]["user"]["id"] = 123
        with self.assertRaisesRegex(IngressRejected, "unauthorized_author"):
            validate_event(event)

    def test_rejects_bot_even_if_owner_id_is_forged(self):
        event = make_event()
        event["comment"]["user"]["type"] = "Bot"
        with self.assertRaisesRegex(IngressRejected, "bot_author"):
            validate_event(event)

    def test_rejects_wrong_repository_and_issue(self):
        event = make_event()
        event["repository"]["full_name"] = "attacker/dw"
        with self.assertRaisesRegex(IngressRejected, "wrong_repository"):
            validate_event(event)
        event = make_event()
        event["issue"]["number"] = 228
        with self.assertRaisesRegex(IngressRejected, "wrong_issue"):
            validate_event(event)

    def test_rejects_pull_request_comments(self):
        event = make_event()
        event["issue"]["pull_request"] = {"url": "https://api.github.com/example"}
        with self.assertRaisesRegex(IngressRejected, "pull_request_comment"):
            validate_event(event)

    def test_rejects_edits_and_deletes(self):
        for action in ("edited", "deleted"):
            event = make_event()
            event["action"] = action
            with self.subTest(action=action), self.assertRaises(IngressRejected):
                validate_event(event)

    def test_rejects_malformed_and_oversized_envelopes(self):
        event = make_event()
        event["comment"]["body"] = "plain text"
        with self.assertRaises(IngressRejected):
            validate_event(event)
        event = make_event()
        event["comment"]["body"] = ENVELOPE_PREFIX + json.dumps({
            "request_id": "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
            "conversation_id": "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1",
            "text": "x" * 3501,
        })
        with self.assertRaisesRegex(IngressRejected, "request_too_large"):
            validate_event(event)

    def test_rejects_unknown_fields(self):
        event = make_event()
        event["comment"]["body"] = ENVELOPE_PREFIX + json.dumps({
            "request_id": "4f2b2a1a-8e6c-4f70-9b23-2a89d4bb7b5d",
            "conversation_id": "a5d2d5b3-8c87-4a3b-8b5d-0c1d8f73d4a1",
            "text": "hello",
            "extra": "not allowed",
        })
        with self.assertRaisesRegex(IngressRejected, "invalid_envelope_fields"):
            validate_event(event)


if __name__ == "__main__":
    unittest.main()
