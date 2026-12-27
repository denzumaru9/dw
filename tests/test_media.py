import hashlib
import shutil
import subprocess
import tempfile
import wave
import unittest
from pathlib import Path
from unittest import mock

from dw_engine.media import (
    MediaInput, MediaKind, MediaProcessingStatus, MediaStatus,
    _loopback_endpoint, _split_jpeg_frames, multimodal_runtime_status, process_local_media_bytes,
    synthesize_local_speech, understand_local_image, validate_media_input,
)


class MediaIntakeTests(unittest.TestCase):
    def descriptor(self, content, *, kind=MediaKind.DOCUMENT, mime="text/markdown", consent=True):
        return MediaInput(kind, mime, len(content), hashlib.sha256(content).hexdigest(), consent)

    def test_extracts_verified_utf8_markdown(self):
        content = b"# DW notes\nLocal-only text."
        result = process_local_media_bytes(self.descriptor(content), content)
        self.assertEqual(MediaProcessingStatus.EXTRACTED_TEXT, result.status)
        self.assertEqual(content.decode("utf-8"), result.text)

    def test_rejects_digest_mismatch(self):
        result = process_local_media_bytes(self.descriptor(b"expected"), b"actual")
        self.assertEqual(MediaProcessingStatus.DIGEST_MISMATCH, result.status)

    def test_requires_owner_consent(self):
        content = b"private text"
        result = process_local_media_bytes(self.descriptor(content, consent=False), content)
        self.assertEqual(MediaProcessingStatus.METADATA_REJECTED, result.status)

    def test_rejects_pdf_signature_mismatch(self):
        content = b"not a pdf"
        result = process_local_media_bytes(self.descriptor(content, mime="application/pdf"), content)
        self.assertEqual(MediaProcessingStatus.INVALID_CONTENT, result.status)

    def test_pdf_extracts_real_text_when_dependencies_are_installed(self):
        try:
            from reportlab.pdfgen import canvas
        except ImportError:
            self.skipTest("optional reportlab test helper is not installed")
        import io
        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer)
        pdf.drawString(72, 720, "DW PDF Parser Works")
        pdf.save()
        content = buffer.getvalue()
        result = process_local_media_bytes(self.descriptor(content, mime="application/pdf"), content)
        self.assertEqual(MediaProcessingStatus.EXTRACTED_TEXT, result.status)
        self.assertIn("DW PDF Parser Works", result.text)

    def test_image_ocr_uses_installed_local_tesseract(self):
        if not shutil.which("tesseract"):
            self.skipTest("Tesseract is not installed")
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow is not installed")
        import io
        image = Image.new("RGB", (640, 180), "white")
        ImageDraw.Draw(image).text((24, 60), "DW OCR TEST", fill="black")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        content = buffer.getvalue()
        result = process_local_media_bytes(self.descriptor(content, kind=MediaKind.IMAGE, mime="image/png"), content)
        self.assertEqual(MediaProcessingStatus.EXTRACTED_TEXT, result.status)
        self.assertIn("DW", result.text.upper())

    def test_tts_generates_real_local_wav_when_espeak_exists(self):
        if not (shutil.which("espeak-ng") or shutil.which("espeak")):
            self.skipTest("eSpeak NG is not installed")
        result = synthesize_local_speech("DW local speech test", language="en")
        self.assertEqual(MediaProcessingStatus.GENERATED_AUDIO, result.status)
        self.assertTrue(result.audio_bytes.startswith(b"RIFF"))
        self.assertEqual("audio/wav", result.media_type)
        self.assertEqual(hashlib.sha256(result.audio_bytes).hexdigest(), result.content_sha256)

    def test_video_mime_is_accepted_only_with_consent_and_bounds(self):
        content = b"\x1aE\xdf\xa3" + b"x" * 100
        item = self.descriptor(content, kind=MediaKind.VIDEO, mime="video/webm")
        self.assertEqual(MediaStatus.ACCEPTED_FOR_LOCAL_PROCESSING, validate_media_input(item).status)

    def test_stt_requires_an_explicit_local_model(self):
        import io
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16000)
            audio.writeframes(bytes(3200))
        content = buffer.getvalue()
        item = self.descriptor(content, kind=MediaKind.AUDIO, mime="audio/wav")
        with mock.patch.dict("os.environ", {"DW_WHISPER_MODEL_PATH": ""}):
            result = process_local_media_bytes(item, content)
        self.assertEqual(MediaProcessingStatus.MODEL_UNAVAILABLE, result.status)

    def test_video_frame_ocr_runs_against_a_real_local_video(self):
        if not shutil.which("ffmpeg") or not shutil.which("tesseract"):
            self.skipTest("FFmpeg and Tesseract are required")
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow is not installed")
        with tempfile.TemporaryDirectory(prefix="dw-video-test-") as temp:
            image_path = Path(temp) / "frame.png"
            video_path = Path(temp) / "clip.mp4"
            image = Image.new("RGB", (640, 180), "white")
            ImageDraw.Draw(image).text((24, 60), "DW VIDEO TEST", fill="black")
            image.save(image_path)
            encoded = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", "-loop", "1", "-framerate", "1",
                 "-i", str(image_path), "-t", "11", "-an", "-c:v", "mpeg4", "-pix_fmt", "yuv420p",
                 str(video_path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False,
            )
            if encoded.returncode != 0:
                self.skipTest("FFmpeg MPEG-4 encoder is unavailable")
            content = video_path.read_bytes()
        item = self.descriptor(content, kind=MediaKind.VIDEO, mime="video/mp4")
        result = process_local_media_bytes(item, content)
        self.assertIn(result.status, {MediaProcessingStatus.EXTRACTED_TEXT, MediaProcessingStatus.EXTRACTED_FRAMES}, result.reason)
        self.assertGreaterEqual(result.frame_count, 1)
        if result.text:
            self.assertIn("DW", result.text.upper())

    def test_video_frame_split_is_bounded_and_valid(self):
        jpeg = b"\xff\xd8" + b"frame" + b"\xff\xd9"
        self.assertEqual([jpeg, jpeg], _split_jpeg_frames(jpeg + jpeg))

    def test_local_vision_requires_local_model(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        import io
        buffer = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(buffer, format="PNG")
        content = buffer.getvalue()
        item = self.descriptor(content, kind=MediaKind.IMAGE, mime="image/png")
        result = understand_local_image(item, content, "Describe this.", env={})
        self.assertEqual(MediaProcessingStatus.MODEL_UNAVAILABLE, result.status)

    def test_tts_reports_missing_runtime_without_fallback(self):
        with mock.patch("dw_engine.media.shutil.which", return_value=None):
            result = synthesize_local_speech("Halo dunia")
        self.assertEqual(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, result.status)

    def test_runtime_status_never_claims_unconfigured_models(self):
        status = multimodal_runtime_status({})
        self.assertFalse(status["network_fallback"])
        self.assertFalse(status["automatic_model_download"])
        self.assertEqual("BLOCKED", status["capabilities"]["speech_to_text"]["status"])
        self.assertEqual("BLOCKED", status["capabilities"]["local_vision_understanding"]["status"])

    def test_remote_vision_endpoint_is_rejected(self):
        with self.assertRaises(ValueError):
            _loopback_endpoint({"DW_LOCAL_VISION_MODEL_URL": "http://example.com:1234/v1/chat/completions"})

    def test_video_rejects_bad_signature(self):
        content = b"this is not video"
        item = self.descriptor(content, kind=MediaKind.VIDEO, mime="video/mp4")
        result = process_local_media_bytes(item, content)
        self.assertEqual(MediaProcessingStatus.INVALID_CONTENT, result.status)


if __name__ == "__main__":
    unittest.main()
