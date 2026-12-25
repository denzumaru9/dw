import hashlib
import unittest

from dw_engine.media import (
    MediaInput,
    MediaKind,
    MediaProcessingStatus,
    MediaStatus,
    process_local_media_bytes,
    validate_media_input,
)


class MediaIntakeTests(unittest.TestCase):
    def descriptor(self, content, *, kind=MediaKind.DOCUMENT, mime="text/markdown", consent=True):
        return MediaInput(
            kind=kind,
            content_type=mime,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            owner_consented=consent,
        )

    def test_extracts_verified_utf8_markdown(self):
        content = b"# DW notes\nLocal-only text."
        result = process_local_media_bytes(self.descriptor(content), content)
        self.assertEqual(MediaProcessingStatus.EXTRACTED_TEXT, result.status)
        self.assertEqual(content.decode("utf-8"), result.text)

    def test_rejects_digest_mismatch(self):
        result = process_local_media_bytes(self.descriptor(b"expected"), b"actual")
        self.assertEqual(MediaProcessingStatus.DIGEST_MISMATCH, result.status)

    def test_pdf_has_no_processor(self):
        content = b"%PDF fake descriptor content"
        result = process_local_media_bytes(self.descriptor(content, mime="application/pdf"), content)
        self.assertEqual(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, result.status)

    def test_requires_owner_consent(self):
        content = b"private text"
        result = process_local_media_bytes(self.descriptor(content, consent=False), content)
        self.assertEqual(MediaProcessingStatus.METADATA_REJECTED, result.status)

    def test_video_is_not_supported(self):
        content = b"video bytes"
        item = self.descriptor(content, kind=MediaKind.VIDEO, mime="video/mp4")
        result = validate_media_input(item)
        self.assertEqual(MediaStatus.UNSUPPORTED, result.status)
