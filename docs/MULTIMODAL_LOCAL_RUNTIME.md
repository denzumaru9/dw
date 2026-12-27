# DW local multimodal runtime

DW's multimodal pipeline is local-only. It does not upload media, fetch remote
models during message handling, call hosted AI APIs, or silently fall back to
a paid provider.

## Recommended zero-cost local stack

| Capability | Runtime | Recommended model | Approx. size / memory | Notes |
|---|---|---|---|---|
| Indonesian STT | whisper.cpp v1.9.6 + FFmpeg | Whisper base multilingual (ggml-base.bin) | 142 MiB file; upstream reports ~388 MB memory | Use DW_WHISPER_LANGUAGE=id. Do not use base.en for Indonesian. |
| Image VLM | llama.cpp v1.2.0 llama-server | ggml-org/SmolVLM-500M-Instruct-GGUF Q8_0 + matching mmproj GGUF | About 437 MB language model plus 109 MB Q8_0 vision projector | Apache-2.0 model card; small initial VLM candidate. |
| Image OCR | Pillow + Tesseract | ind+eng language data | CPU-only | OCR reads text; it is not image understanding. |

Whisper upstream documents 142 MiB / approximately 388 MB for its multilingual
base model. Its tiny multilingual model is 75 MiB / approximately 273 MB, but
base is the preferred starting point for Indonesian accuracy. The selected
model is multilingual, not base.en.

SmolVLM-500M is a compact VLM supported by llama.cpp multimodal server. The
GGUF language weights and matching multimodal projector (mmproj) are both
required. Keep both in a private local model directory. Do not commit either
file. Use Q8_0 as the initial size/quality compromise; validate quality on
representative images before accepting it.

## Build the pinned local runtimes

Run this script explicitly in the Codespace. It builds open-source runtime
binaries from pinned upstream tags. It does not install system packages or
download model weights.

    bash scripts/prepare_local_multimodal_runtimes.sh

The script uses two build jobs by default. Set DW_BUILD_JOBS=1 on a memory
constrained machine. Binaries are installed under
~/.local/share/dw/multimodal/bin unless DW_MULTIMODAL_ROOT is set.

Add the binary directory to PATH and install FFmpeg plus Python dependencies
through the Codespace's normal package setup. Place the Whisper model at a
private absolute path and configure:

    export PATH="$HOME/.local/share/dw/multimodal/bin:$PATH"
    export DW_WHISPER_MODEL_PATH="/absolute/private/path/ggml-base.bin"
    export DW_WHISPER_LANGUAGE="id"

For VLM, supply the SmolVLM-500M Q8_0 GGUF and its matching mmproj GGUF from
the official ggml-org/SmolVLM-500M-Instruct-GGUF model repository. Start the
server locally (replace the two paths with the files you obtained):

    "$HOME/.local/share/dw/multimodal/bin/llama-server" \
      -m "/absolute/private/path/SmolVLM-500M-Instruct-Q8_0.gguf" \
      --mmproj "/absolute/private/path/mmproj-SmolVLM-500M-Instruct-Q8_0.gguf" \
      --alias dw-smolvlm-500m --host 127.0.0.1 --port 11435 --ctx-size 2048

Then configure DW in the same runtime environment:

    export DW_LOCAL_VISION_MODEL="dw-smolvlm-500m"
    export DW_LOCAL_VISION_MODEL_URL="http://127.0.0.1:11435/v1/chat/completions"

The server must bind to loopback only. Do not expose its port publicly or via a
Codespaces public port. DW rejects non-loopback endpoints and HTTP redirects.

## Real local acceptance

After both model files and runtimes are present, run this command from the
repository root:

    python scripts/dw_multimodal_acceptance.py

The script resolves the repository root from its own file location, so this
documented direct invocation does not require PYTHONPATH configuration. It
creates a short Indonesian audio fixture with offline eSpeak NG and sends it
through the actual local whisper.cpp model. The STT check requires a non-empty
transcript containing the key fixture words "transkripsi" and "lokal".

It also creates a synthetic image containing a red rectangle and no embedded
text, then sends it to the actual local VLM. The VLM check requires the model
response to identify both the red color and rectangular shape; OCR output or
a generic non-empty response is not sufficient. Success requires both checks
and prints DW_MULTIMODAL_ACCEPTANCE_OK. This is separate from CI contract
tests; do not mark STT/VLM accepted based on CI alone.

## Implemented processors

| Capability | Local component | What it does |
|---|---|---|
| PDF | pypdf | Bounded text extraction from non-encrypted PDFs |
| Image OCR | Pillow + Tesseract | Image validation and OCR |
| Speech-to-text | whisper.cpp + FFmpeg | Local audio normalization and transcription |
| Text-to-speech | eSpeak NG | Offline WAV synthesis |
| Image understanding | llama.cpp + SmolVLM | Local vision-language inference |
| Video | FFmpeg + Tesseract | Samples at most 8 frames, then OCRs text |

Text-only PDF extraction is not OCR. Scanned-PDF OCR and full semantic video
understanding are not claimed in this phase.

## Runtime verification

Call multimodal_runtime_status() to inspect local prerequisites. A capability
is READY only when its required executable/package/model is present. VLM
readiness additionally requires a live acceptance request; configured values
alone are not proof. CI fixtures do not prove real STT/VLM quality.

## Safety and limits

- Explicit owner consent, SHA-256, MIME/signature, and byte-size checks precede processing.
- No media URL or remote provider is accepted by the intake processor.
- PDF: max 20 MiB / 100 pages / 100,000 extracted characters.
- Image: max 10 MiB / 20 million pixels.
- Audio: max 10 MiB / 5 minutes after FFmpeg normalization.
- Video: max 50 MiB / 8 sampled frames; no audio extraction.
- TTS input: max 4,000 characters; generated WAV max 10 MiB.
- Subprocesses use argument arrays, bounded timeouts, bounded output, and no shell.
- Encrypted PDFs and unsupported/corrupt formats fail closed.
