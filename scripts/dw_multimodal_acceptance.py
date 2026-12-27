#!/usr/bin/env python3
"""Live local STT/VLM acceptance; requires explicitly supplied local model files."""
from __future__ import annotations
import hashlib
import io
import sys
from PIL import Image, ImageDraw
from dw_engine.media import MediaInput, MediaKind, MediaProcessingStatus, process_local_media_bytes, synthesize_local_speech, understand_local_image

def descriptor(kind: MediaKind, mime: str, data: bytes) -> MediaInput:
    return MediaInput(kind, mime, len(data), hashlib.sha256(data).hexdigest(), True)

def main() -> int:
    failures: list[str] = []
    spoken = synthesize_local_speech("Uji transkripsi lokal DW.", language="id")
    if spoken.status is not MediaProcessingStatus.GENERATED_AUDIO:
        failures.append("TTS fixture unavailable: " + spoken.reason)
    else:
        audio = process_local_media_bytes(descriptor(MediaKind.AUDIO, "audio/wav", spoken.audio_bytes), spoken.audio_bytes)
        print("STT:", audio.status.value, audio.reason)
        print("STT_TEXT:", audio.text[:500])
        if audio.status is not MediaProcessingStatus.EXTRACTED_TEXT or not audio.text.strip():
            failures.append("whisper.cpp did not return a transcript")
    image = Image.new("RGB", (512, 320), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((120, 70, 390, 260), fill="red")
    draw.text((20, 20), "DW LOCAL VLM TEST", fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    image_bytes = buffer.getvalue()
    result = understand_local_image(descriptor(MediaKind.IMAGE, "image/png", image_bytes), image_bytes, "Describe the main shape and its color.")
    print("VLM:", result.status.value, result.reason)
    print("VLM_TEXT:", result.text[:1000])
    if result.status is not MediaProcessingStatus.EXTRACTED_TEXT or not result.text.strip():
        failures.append("Local VLM did not return a description")
    if failures:
        for failure in failures: print("FAIL:", failure, file=sys.stderr)
        return 1
    print("DW_MULTIMODAL_ACCEPTANCE_OK")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
