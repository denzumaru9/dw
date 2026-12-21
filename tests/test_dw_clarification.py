"""Regression tests for DW's ask-the-owner clarification contract."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from dw_engine.clarification import (
    ClarificationError,
    consume_answer,
    read_request,
    save_answer,
    write_request,
)


class ClarificationContractTests(unittest.TestCase):
    def test_question_is_persisted_and_answer_is_bound_to_its_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request_path = root / ".dw" / "clarification-request.json"
            answer_path = root / ".dw" / "clarification-answer.json"
            request = write_request(
                {
                    "question": "Should the report include archived records?",
                    "reason": "The task does not specify the reporting scope.",
                    "missing_information": ["Whether archived records are in scope"],
                },
                task="Build the report",
                output_path=request_path,
            )
            self.assertEqual(request["status"], "NEEDS_INPUT")
            self.assertEqual(read_request(request_path)["request_id"], request["request_id"])
            self.assertIsNone(consume_answer(request_path=request_path, answer_path=answer_path))

            saved = save_answer(
                "Include active records only.",
                request_path=request_path,
                output_path=answer_path,
            )
            self.assertEqual(saved["request_id"], request["request_id"])
            self.assertEqual(
                consume_answer(request_path=request_path, answer_path=answer_path),
                "Include active records only.",
            )

    def test_malformed_question_is_rejected(self):
        with self.assertRaises(ClarificationError):
            write_request(
                {"question": "?", "reason": "Not enough detail"},
                output_path=Path(tempfile.gettempdir()) / "unused-dw-question.json",
            )

    def test_answer_for_another_request_is_not_consumed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request_path = root / "request.json"
            answer_path = root / "answer.json"
            request = write_request(
                {"question": "Which timezone should the report use?", "reason": "Timezone is unspecified."},
                output_path=request_path,
            )
            answer_path.write_text(json.dumps({
                "schema": 1,
                "status": "ANSWERED",
                "request_id": "stale-request-id",
                "answer": "UTC",
            }), encoding="utf-8")
            self.assertIsNone(consume_answer(request_path=request_path, answer_path=answer_path))
            self.assertTrue(request["request_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
