import unittest

from dw_engine.conversation import ConversationEngine


class FakeMailbox:
    def list_history(self, *, after=0, limit=100):
        return []


class ConversationQualityIntegrationTests(unittest.TestCase):
    def test_reply_removes_repeated_lines_before_returning(self):
        repeated = "DW memisahkan kemampuan native dan model-assisted secara eksplisit."
        engine = ConversationEngine(infer=lambda *_args, **_kwargs: (
            f"Ringkasan\n{repeated}\n\nUlangan\n{repeated}", "local", "fixture"
        ))
        answer = engine.reply(FakeMailbox(), "Jelaskan kemampuan DW.")
        self.assertEqual(answer.count(repeated), 1)

    def test_stream_removes_repeated_lines_without_disabling_streaming(self):
        repeated = "DW memeriksa bukti sebelum menyatakan tugas selesai."
        emitted = []

        def stream(*_args, **_kwargs):
            for chunk in ("1. Validasi\n", repeated[:24], repeated[24:] + "\n",
                          "2. Validasi\n", repeated + "\n", "3. Hasil berbeda\n",
                          "DW tetap melaporkan keterbatasan secara jelas."):
                emitted.append(chunk)
                yield chunk

        engine = ConversationEngine(stream_infer=stream)
        result = "".join(engine.stream_reply(FakeMailbox(), "Uji alur."))
        self.assertEqual(result.count(repeated), 1)
        self.assertIn("Hasil berbeda", result)
        self.assertGreater(len(emitted), 1)


if __name__ == "__main__":
    unittest.main()
