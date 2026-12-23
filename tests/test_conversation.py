import unittest

from dw_engine.conversation import ConversationConfig, ConversationEngine


class FakeMailbox:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def list_history(self, *, after=0, limit=100):
        return [row for row in self.rows if row["id"] > after][:limit]


class ConversationContextBudgetTests(unittest.TestCase):
    def capture_engine(self, config):
        captured = {}

        def infer(prompt, *, json_mode=False):
            captured["prompt"] = prompt
            captured["json_mode"] = json_mode
            return "jawaban", "local", "test-model"

        return ConversationEngine(config=config, infer=infer), captured

    @staticmethod
    def dynamic_sections(prompt):
        knowledge = prompt.split("Knowledge relevan:\n", 1)[1].split(
            "\n\nRiwayat percakapan terbaru:", 1
        )[0]
        history = prompt.split("Riwayat percakapan terbaru:\n", 1)[1].split(
            "\n\nPesan pemilik saat ini:", 1
        )[0]
        current = prompt.split("Pesan pemilik saat ini:\n", 1)[1].split(
            "\n\nBalasan DW:", 1
        )[0]
        if knowledge == "(tidak ada knowledge relevan)":
            knowledge = ""
        if history == "(belum ada)":
            history = ""
        return knowledge, history, current

    def test_total_dynamic_context_includes_history_knowledge_and_current_input(self):
        rows = [
            {"id": 1, "direction": "owner_to_dw", "text": "H" * 500, "status": "processed"},
            {"id": 2, "direction": "dw_to_owner", "text": "R" * 500, "status": "delivered"},
        ]
        engine, captured = self.capture_engine(ConversationConfig(max_context_chars=1000))
        current = "C" * 200
        knowledge = [{"category": "uji", "provenance": "fixture", "content": "K" * 1200}]

        result = engine.reply(FakeMailbox(rows), current, knowledge=knowledge)

        self.assertEqual(result, "jawaban")
        self.assertFalse(captured["json_mode"])
        sections = self.dynamic_sections(captured["prompt"])
        self.assertEqual(sections[2], current)
        self.assertTrue(sections[0])
        self.assertTrue(sections[1])
        self.assertLessEqual(len(sections[0]), (1000 - len(current)) // 3)
        self.assertLessEqual(sum(map(len, sections)), 1000)

    def test_history_uses_remaining_budget_when_no_knowledge_is_available(self):
        rows = [
            {"id": 1, "direction": "dw_to_owner", "text": "OLD-" + "x" * 500, "status": "delivered"},
            {"id": 2, "direction": "dw_to_owner", "text": "LATEST-" + "y" * 500, "status": "delivered"},
        ]
        engine, captured = self.capture_engine(ConversationConfig(max_context_chars=1000))
        current = "C" * 200

        engine.reply(FakeMailbox(rows), current)

        knowledge, history, current_section = self.dynamic_sections(captured["prompt"])
        self.assertEqual(knowledge, "")
        self.assertEqual(current_section, current)
        self.assertIn("LATEST-", history)
        self.assertGreaterEqual(history.count("y"), 100)
        self.assertLessEqual(len(history) + len(current_section), 1000)

    def test_oversized_current_message_is_rejected_before_inference(self):
        engine, captured = self.capture_engine(ConversationConfig(max_context_chars=1000))

        with self.assertRaisesRegex(ValueError, "exceeds the configured context budget"):
            engine.reply(FakeMailbox(), "x" * 1001)

        self.assertNotIn("prompt", captured)

    def test_rendered_labels_and_separators_are_included_in_budget(self):
        rows = [
            {"id": 1, "direction": "owner_to_dw", "text": "H" * 500, "status": "processed"},
            {"id": 2, "direction": "dw_to_owner", "text": "R" * 500, "status": "delivered"},
        ]
        engine, captured = self.capture_engine(ConversationConfig(max_context_chars=1000))
        current = "C" * 200
        knowledge = [
            {"category": "category-" + "a" * 60, "provenance": "source-" + "b" * 110, "content": "K" * 1200},
            {"category": "second", "provenance": "fixture", "content": "Q" * 100},
        ]

        engine.reply(FakeMailbox(rows), current, knowledge=knowledge)

        knowledge_text, history_text, current_text = self.dynamic_sections(captured["prompt"])
        self.assertLessEqual(len(current_text) + len(knowledge_text) + len(history_text), 1000)
        self.assertLessEqual(len(knowledge_text), (1000 - len(current_text)) // 3)
        self.assertIn("[Kategori:", knowledge_text)
        self.assertIn("DW: ", history_text)
        self.assertIn("R" * 100, history_text)


if __name__ == "__main__":
    unittest.main()
