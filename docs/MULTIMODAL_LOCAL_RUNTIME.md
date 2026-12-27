# DW local multimodal runtime

DW's multimodal pipeline is local-only. It does not upload media, fetch remote
models, call hosted AI APIs, or silently fall back to a paid provider.

## Implemented processors

| Capability | Local component | What it does | Runtime dependency |
|---|---|---|---|
| PDF | pypdf | Bounded text extraction from non-encrypted PDFs | Python package |
| Image OCR | Pillow + Tesseract | Image validation and OCR | Python package + Tesseract/language data |
| Speech-to-text | whisper.cpp + FFmpeg | Local audio normalization and transcription | CLI binary + manually supplied model file |
| Text-to-speech | eSpeak NG | Offline WAV synthesis | eSpeak NG CLI |
| Image understanding | OpenAI-compatible local vision endpoint | Sends image bytes as data URI to loopback VLM | Local VLM server + model |
| Video | FFmpeg + Tesseract | Samples at most 8 frames, at 1 frame / 10 seconds, then OCRs text | FFmpeg + Tesseract |

Text-only PDF extraction is not OCR. Scanned PDFs return an explicit unavailable
result; use image OCR per page in a separately authorized extension rather than
claiming scanned-document support.

## Install free components

Python dependencies are listed in requirements-multimodal.txt. On Debian/Ubuntu:

    sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-ind ffmpeg espeak-ng

Install whisper.cpp and its model separately from its upstream project. Place
the model in a private local path and set DW_WHISPER_MODEL_PATH. Do not commit
model weights. Configure DW_LOCAL_VISION_MODEL and
DW_LOCAL_VISION_MODEL_URL only when a local OpenAI-compatible vision-language
server is running on loopback. The vision endpoint is rejected unless it uses
HTTP loopback with an explicit port.

## Runtime verification

Call multimodal_runtime_status() to inspect actual local prerequisites. A
capability is READY only when its required executable/package/model is
present. local_vision_understanding is CONFIGURED when a local model and
loopback endpoint are configured; the endpoint still requires a real request
acceptance test. all_capabilities_ready remains false while any capability
is blocked or only configured.

CI can test deterministic parsing, validation, limits, and fail-closed behavior.
CI fixtures/mocks do not prove real OCR, STT, TTS, or VLM quality. A local model
and actual media corpus are required for operational acceptance.

## Safety and limits

- Explicit owner consent, SHA-256, MIME/signature, and byte-size checks precede processing.
- No filesystem paths or URLs are accepted as media inputs; processors receive bytes.
- PDF: max 20 MiB / 100 pages / 100,000 extracted characters.
- Image: max 10 MiB / 20 million pixels.
- Audio: max 10 MiB / 5 minutes after FFmpeg normalization.
- Video: max 50 MiB / 8 sampled frames; no audio extraction.
- TTS input: max 4,000 characters; generated WAV max 10 MiB.
- Subprocesses use argument arrays, bounded timeouts, bounded output, and no shell.
- Encrypted PDFs and unsupported/corrupt formats fail closed.
