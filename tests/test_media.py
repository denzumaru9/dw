import hashlib
import unittest
from unittest import mock

from dw_engine.media import (
    MediaInput, MediaKind, MediaProcessingStatus, MediaStatus,
    _split_jpeg_frames, multimodal_runtime_status, process_local_media_bytes,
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

    def test_pdf_parser_is_used_when_dependency_exists(self):
        try:
            from pypdf import PdfWriter
        except ImportError:
            self.skipTest("optional pypdf is not installed")
        import io
        writer = PdfWriter()
        writer.add_blank_page(width=72, height=72)
        buffer = io.BytesIO()
        writer.write(buffer)
        content = buffer.getvalue()
        result = process_local_media_bytes(self.descriptor(content, mime="application/pdf"), content)
        self.assertEqual(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, result.status)

    def test_video_mime_is_accepted_only_with_consent_and_bounds(self):
        content = b"\x1aE\xdf\xa3" + b"x" * 100
        item = self.descriptor(content, kind=MediaKind.VIDEO, mime="video/webm")
        self.assertEqual(MediaStatus.ACCEPTED_FOR_LOCAL_PROCESSING, validate_media_input(item).status)

    def test_video_frame_split_is_bounded_and_valid(self):
        jpeg = b"\xff\xd8" + b"frame" + b"\xff\xd9"
        self.assertEqual([jpeg, jpeg], _split_jpeg_frames(jpeg + jpeg))

    def test_local_vision_requires_local_model(self):
        content = b"not-an-image"
        item = self.descriptor(content, kind=MediaKind.IMAGE, mime="image/jpeg")
        result = understand_local_image(item, content, "Describe this.", env={})
        self.assertEqual(MediaProcessingStatus.INVALID_CONTENT, result.status)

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

    def test_video_rejects_bad_signature(self):
        content = b"this is not video"
        item = self.descriptor(content, kind=MediaKind.VIDEO, mime="video/mp4")
        result = process_local_media_bytes(item, content)
        self.assertEqual(MediaProcessingStatus.INVALID_CONTENT, result.status)


if __name__ == "__main__":
    unittest.main()
