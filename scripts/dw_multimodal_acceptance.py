#!/usr/bin/env python3
"""Live local STT/VLM acceptance; requires explicitly supplied local model files."""
from __future__ import annotations

import hashlib
import io
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

# Direct execution sets sys.path[0] to scripts/, not the repository root.
# Resolve the checkout from this file so the documented command works without
# requiring callers to configure PYTHONPATH or alter their active checkout.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from dw_engine.media import (
    MediaInput,
    MediaKind,
    MediaProcessingStatus,
    process_local_media_bytes,
    synthesize_local_speech,
    understand_local_image,
)


def descriptor(kind: MediaKind, mime: str, data: bytes) -> MediaInput:
    return MediaInput(kind, mime, len(data), hashlib.sha256(data).hexdigest(), True)


def main() -> int:
    failures: list[str] = []

    spoken = synthesize_local_speech("Uji transkripsi lokal DW.", language="id")
    if spoken.status is not MediaProcessingStatus.GENERATED_AUDIO:
        failures.append("TTS fixture unavailable: " + spoken.reason)
    else:
        audio = process_local_media_bytes(
            descriptor(MediaKind.AUDIO, "audio/wav", spoken.audio_bytes),
            spoken.audio_bytes,
        )
        transcript = audio.text.casefold()
        print("STT:", audio.status.value, audio.reason)
        print("STT_TEXT:", audio.text[:500])
        if audio.status is not MediaProcessingStatus.EXTRACTED_TEXT or not transcript.strip():
            failures.append("whisper.cpp did not return a transcript")
        elif not all(token in transcript for token in ("transkripsi", "lokal")):
            failures.append("Whisper transcript did not recover the key Indonesian fixture words")

    # No embedded text: OCR alone must not be able to satisfy the VLM check.
    image = Image.new("RGB", (512, 320), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((120, 70, 390, 260), fill="red")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    image_bytes = buffer.getvalue()
    result = understand_local_image(
        descriptor(MediaKind.IMAGE, "image/png", image_bytes),
        image_bytes,
        "Ignore the background. Identify the color and geometric shape of the large filled object. Answer with both its color and shape.",
    )
    answer = result.text.casefold()
    print("VLM:", result.status.value, result.reason)
    print("VLM_TEXT:", result.text[:1000])
    if result.status is not MediaProcessingStatus.EXTRACTED_TEXT or not answer.strip():
        failures.append("Local VLM did not return a description")
    else:
        color_ok = re.search(r"\b(red|crimson|scarlet)\b", answer) is not None
        shape_ok = re.search(r"\b(rectangle|rectangular)\b", answer) is not None
        if not color_ok or not shape_ok:
            failures.append("VLM did not identify both the red color and rectangular shape")

    if failures:
        for failure in failures:
            print("FAIL:", failure, file=sys.stderr)
        return 1

    print("DW_MULTIMODAL_ACCEPTANCE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
