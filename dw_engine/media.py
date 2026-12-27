"""Privacy-first local multimodal processors for DW.

All processing is byte-in/byte-out, consent-gated, bounded, and local-only.
Optional runtimes are detected explicitly; missing models/tools are BLOCKED rather
than replaced with mocks or cloud services.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


class MediaKind(str, Enum):
    IMAGE = "image"
    DOCUMENT = "document"
    AUDIO = "audio"
    VIDEO = "video"


class MediaStatus(str, Enum):
    ACCEPTED_FOR_LOCAL_PROCESSING = "accepted_for_local_processing"
    CONSENT_REQUIRED = "consent_required"
    UNSUPPORTED = "unsupported"
    TOO_LARGE = "too_large"
    INVALID_METADATA = "invalid_metadata"


_LIMITS = {
    MediaKind.IMAGE: 10 * 1024 * 1024,
    MediaKind.DOCUMENT: 20 * 1024 * 1024,
    MediaKind.AUDIO: 10 * 1024 * 1024,
    MediaKind.VIDEO: 50 * 1024 * 1024,
}
_MIME = {
    MediaKind.IMAGE: {"image/jpeg", "image/png", "image/webp"},
    MediaKind.DOCUMENT: {"application/pdf", "text/plain", "text/markdown"},
    MediaKind.AUDIO: {"audio/wav", "audio/mpeg", "audio/ogg", "audio/mp4"},
    MediaKind.VIDEO: {"video/mp4", "video/webm", "video/quicktime"},
}
MAX_EXTRACTED_CHARS = 100_000
MAX_IMAGE_PIXELS = 20_000_000
MAX_PDF_PAGES = 100
MAX_VIDEO_FRAMES = 8
MAX_AUDIO_SECONDS = 300


@dataclass(frozen=True)
class MediaInput:
    kind: MediaKind
    content_type: str
    size_bytes: int
    sha256: str
    owner_consented: bool


@dataclass(frozen=True)
class MediaIntakeResult:
    status: MediaStatus
    reason: str
    max_size_bytes: int = 0


def _mime(item: MediaInput) -> str:
    return item.content_type.split(";", 1)[0].strip().lower()


def validate_media_input(item: MediaInput) -> MediaIntakeResult:
    """Validate a caller-supplied descriptor without touching media bytes."""
    if not isinstance(item, MediaInput):
        return MediaIntakeResult(MediaStatus.INVALID_METADATA, "Media descriptor is required.")
    if not isinstance(item.kind, MediaKind):
        return MediaIntakeResult(MediaStatus.INVALID_METADATA, "Unknown media kind.")
    if isinstance(item.size_bytes, bool) or not isinstance(item.size_bytes, int) or item.size_bytes < 1:
        return MediaIntakeResult(MediaStatus.INVALID_METADATA, "Media size must be a positive integer.")
    if not isinstance(item.sha256, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", item.sha256):
        return MediaIntakeResult(MediaStatus.INVALID_METADATA, "A SHA-256 content digest is required.")
    if not isinstance(item.content_type, str):
        return MediaIntakeResult(MediaStatus.INVALID_METADATA, "A MIME content type is required.")
    mime = _mime(item)
    if mime not in _MIME[item.kind]:
        return MediaIntakeResult(MediaStatus.UNSUPPORTED, "This media format is not supported.")
    limit = _LIMITS[item.kind]
    if item.size_bytes > limit:
        return MediaIntakeResult(MediaStatus.TOO_LARGE, "Media exceeds the configured size limit.", limit)
    if item.owner_consented is not True:
        return MediaIntakeResult(MediaStatus.CONSENT_REQUIRED, "Owner consent is required before media processing.", limit)
    return MediaIntakeResult(MediaStatus.ACCEPTED_FOR_LOCAL_PROCESSING, "Metadata accepted; content digest and format must still be verified.", limit)


class MediaProcessingStatus(str, Enum):
    EXTRACTED_TEXT = "extracted_text"
    EXTRACTED_FRAMES = "extracted_frames"
    GENERATED_AUDIO = "generated_audio"
    METADATA_REJECTED = "metadata_rejected"
    DIGEST_MISMATCH = "digest_mismatch"
    PROCESSOR_UNAVAILABLE = "processor_unavailable"
    MODEL_UNAVAILABLE = "model_unavailable"
    INVALID_CONTENT = "invalid_content"
    PROCESSING_FAILED = "processing_failed"


@dataclass(frozen=True)
class MediaProcessingResult:
    status: MediaProcessingStatus
    reason: str
    text: str = ""
    content_sha256: str = ""
    audio_bytes: bytes = b""
    media_type: str = ""
    frame_count: int = 0


def _verified_content(item: MediaInput, content: bytes):
    validation = validate_media_input(item)
    if validation.status is not MediaStatus.ACCEPTED_FOR_LOCAL_PROCESSING:
        return None, MediaProcessingResult(MediaProcessingStatus.METADATA_REJECTED, validation.reason)
    if not isinstance(content, bytes):
        return None, MediaProcessingResult(MediaProcessingStatus.INVALID_CONTENT, "Media content must be supplied as bytes.")
    if len(content) != item.size_bytes:
        return None, MediaProcessingResult(MediaProcessingStatus.DIGEST_MISMATCH, "Actual byte length differs from the declared size.")
    digest = hashlib.sha256(content).hexdigest()
    if digest.lower() != item.sha256.lower():
        return None, MediaProcessingResult(MediaProcessingStatus.DIGEST_MISMATCH, "Content SHA-256 does not match the supplied descriptor.")
    return digest, None


def _result(status, reason, digest="", text="", frame_count=0):
    return MediaProcessingResult(status, reason, text=text[:MAX_EXTRACTED_CHARS], content_sha256=digest, frame_count=frame_count)


def _require_magic(mime: str, content: bytes) -> bool:
    signatures = {
        "application/pdf": (b"%PDF-",),
        "image/jpeg": (b"\xff\xd8\xff",),
        "image/png": (b"\x89PNG\r\n\x1a\n",),
        "audio/wav": (b"RIFF", b"RF64"),
    }
    if mime in {"text/plain", "text/markdown"}:
        return True
    if mime == "image/webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if mime == "audio/mpeg":
        return content.startswith(b"ID3") or (len(content) > 1 and content[0] == 0xff and content[1] & 0xe0 == 0xe0)
    if mime == "audio/ogg":
        return content.startswith(b"OggS")
    if mime in {"audio/mp4", "video/quicktime"}:
        return len(content) >= 12 and content[4:8] == b"ftyp"
    if mime == "video/mp4":
        return len(content) >= 12 and content[4:8] == b"ftyp"
    if mime == "video/webm":
        return content.startswith(b"\x1aE\xdf\xa3")
    return any(content.startswith(prefix) for prefix in signatures.get(mime, ()))


def _extract_pdf(content: bytes, digest: str) -> MediaProcessingResult:
    try:
        from pypdf import PdfReader
    except ImportError:
        return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "Install the free local pypdf dependency to enable PDF parsing.", digest)
    try:
        reader = PdfReader(__import__("io").BytesIO(content), strict=True)
        if reader.is_encrypted:
            return _result(MediaProcessingStatus.INVALID_CONTENT, "Encrypted PDFs are not processed without an explicit password workflow.", digest)
        if len(reader.pages) > MAX_PDF_PAGES:
            return _result(MediaProcessingStatus.INVALID_CONTENT, "PDF exceeds the configured page limit.", digest)
        chunks = []
        total = 0
        for page in reader.pages:
            text = page.extract_text() or ""
            total += len(text)
            if total > MAX_EXTRACTED_CHARS:
                return _result(MediaProcessingStatus.INVALID_CONTENT, "PDF extracted text exceeds the configured output limit.", digest)
            chunks.append(text)
        extracted = "\n\n".join(chunks).strip()
        if not extracted:
            return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "PDF has no extractable text; scanned-page OCR is not implicit.", digest)
        return _result(MediaProcessingStatus.EXTRACTED_TEXT, "PDF text extracted locally after digest and page-limit checks.", digest, extracted)
    except Exception as exc:
        return _result(MediaProcessingStatus.INVALID_CONTENT, "PDF parsing failed: " + type(exc).__name__, digest)


def _validate_image(content: bytes, mime: str):
    try:
        from PIL import Image
        import io
    except ImportError:
        return None, "Install the free local Pillow dependency to enable image validation."
    try:
        with Image.open(io.BytesIO(content)) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                return None, "Image decoder rejected the declared format."
            width, height = image.size
            if width < 1 or height < 1 or width * height > MAX_IMAGE_PIXELS:
                return None, "Image dimensions exceed the configured pixel limit."
            image.verify()
        return (width, height), ""
    except Exception:
        return None, "Image bytes are malformed or do not match their declared format."


def _run_local(command, *, input_bytes=None, timeout=30, output_limit=MAX_EXTRACTED_CHARS):
    try:
        completed = subprocess.run(command, input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False, timeout=timeout, shell=False)
    except FileNotFoundError:
        return None, "Required local executable is not installed."
    except subprocess.TimeoutExpired:
        return None, "Local processor exceeded its time limit."
    if completed.returncode != 0:
        return None, "Local processor failed with exit code " + str(completed.returncode) + "."
    if len(completed.stdout) > output_limit:
        return None, "Local processor output exceeded its configured limit."
    return completed.stdout, ""


def process_local_media_bytes(item: MediaInput, content: bytes) -> MediaProcessingResult:
    """Dispatch verified document/image/audio/video bytes to local processors."""
    digest, failure = _verified_content(item, content)
    if failure:
        return failure
    mime = _mime(item)
    if not _require_magic(mime, content):
        return _result(MediaProcessingStatus.INVALID_CONTENT, "Content signature does not match the declared media type.", digest)
    if item.kind is MediaKind.DOCUMENT:
        if mime == "application/pdf":
            return _extract_pdf(content, digest)
        if b"\x00" in content:
            return _result(MediaProcessingStatus.INVALID_CONTENT, "Text document contains a NUL byte.", digest)
        try:
            text = content.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            return _result(MediaProcessingStatus.INVALID_CONTENT, "Text document is not valid UTF-8.", digest)
        if not text.strip():
            return _result(MediaProcessingStatus.INVALID_CONTENT, "Text document is empty.", digest)
        return _result(MediaProcessingStatus.EXTRACTED_TEXT, "Text extracted locally after consent, size, MIME, length, and digest checks.", digest, text)
    if item.kind is MediaKind.IMAGE:
        dimensions, reason = _validate_image(content, mime)
        if dimensions is None:
            status = MediaProcessingStatus.PROCESSOR_UNAVAILABLE if reason.startswith("Install") else MediaProcessingStatus.INVALID_CONTENT
            return _result(status, reason, digest)
        if not shutil.which("tesseract"):
            return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "Tesseract OCR is not installed; image validation passed but OCR is BLOCKED.", digest)
        language = os.environ.get("DW_OCR_LANG", "eng+ind")
        if not re.fullmatch(r"[a-zA-Z0-9_+.-]{1,64}", language):
            return _result(MediaProcessingStatus.INVALID_CONTENT, "OCR language configuration is invalid.", digest)
        output, reason = _run_local(["tesseract", "stdin", "stdout", "-l", language], input_bytes=content, timeout=45)
        if output is None:
            return _result(MediaProcessingStatus.PROCESSING_FAILED, reason, digest)
        text = output.decode("utf-8", errors="replace").strip()
        return _result(MediaProcessingStatus.EXTRACTED_TEXT, "Image OCR completed by local Tesseract.", digest, text) if text else _result(MediaProcessingStatus.INVALID_CONTENT, "OCR produced no readable text.", digest)
    if item.kind is MediaKind.AUDIO:
        model = os.environ.get("DW_WHISPER_MODEL_PATH", "").strip()
        if not model or not os.path.isfile(model) or os.path.islink(model):
            return _result(MediaProcessingStatus.MODEL_UNAVAILABLE, "A local Whisper model file must be installed and DW_WHISPER_MODEL_PATH configured; no model is downloaded automatically.", digest)
        binary = shutil.which("whisper-cli") or shutil.which("main")
        if not binary:
            return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "whisper.cpp CLI is not installed; speech-to-text is BLOCKED.", digest)
        if not shutil.which("ffmpeg"):
            return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "FFmpeg is required to normalize supported audio into WAV locally.", digest)
        with tempfile.TemporaryDirectory(prefix="dw-audio-") as temp:
            source, wav = os.path.join(temp, "source.bin"), os.path.join(temp, "audio.wav")
            Path(source).write_bytes(content)
            converted, reason = _run_local(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", source, "-t", str(MAX_AUDIO_SECONDS), "-ac", "1", "-ar", "16000", wav], timeout=60, output_limit=1024)
            if converted is None or not os.path.isfile(wav):
                return _result(MediaProcessingStatus.INVALID_CONTENT, reason or "Audio normalization failed.", digest)
            language = os.environ.get("DW_WHISPER_LANGUAGE", "auto").strip().lower()
            if not re.fullmatch(r"[a-z]{2,8}|auto", language):
                return _result(MediaProcessingStatus.INVALID_CONTENT, "Whisper language configuration is invalid.", digest)
            output, reason = _run_local([binary, "-m", model, "-f", wav, "-l", language, "-nt", "-np"], timeout=180)
            if output is None:
                return _result(MediaProcessingStatus.PROCESSING_FAILED, reason, digest)
            text = output.decode("utf-8", errors="replace").strip()
            return _result(MediaProcessingStatus.EXTRACTED_TEXT, "Speech transcribed locally by whisper.cpp.", digest, text) if text else _result(MediaProcessingStatus.INVALID_CONTENT, "Speech recognizer returned no text.", digest)
    if item.kind is MediaKind.VIDEO:
        if not shutil.which("ffmpeg"):
            return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "FFmpeg is not installed; local video frame extraction is BLOCKED.", digest)
        with tempfile.TemporaryDirectory(prefix="dw-video-") as temp:
            source = os.path.join(temp, "source.bin")
            Path(source).write_bytes(content)
            output, reason = _run_local(["ffmpeg", "-nostdin", "-v", "error", "-i", source, "-vf", "fps=1/10,scale=1280:-2", "-frames:v", str(MAX_VIDEO_FRAMES), "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"], timeout=90, output_limit=40 * 1024 * 1024)
            if output is None:
                return _result(MediaProcessingStatus.INVALID_CONTENT, reason, digest)
            frames = _split_jpeg_frames(output)
            if not frames:
                return _result(MediaProcessingStatus.INVALID_CONTENT, "No valid frames could be extracted from the video.", digest)
            if not shutil.which("tesseract"):
                return _result(MediaProcessingStatus.EXTRACTED_FRAMES, "Video frames extracted locally; Tesseract is not installed, so frame OCR is BLOCKED.", digest, frame_count=len(frames))
            texts = []
            for frame in frames:
                text, _ = _run_local(["tesseract", "stdin", "stdout", "-l", os.environ.get("DW_OCR_LANG", "eng+ind")], input_bytes=frame, timeout=30)
                if text:
                    value = text.decode("utf-8", errors="replace").strip()
                    if value:
                        texts.append(value)
            if not texts:
                return _result(MediaProcessingStatus.EXTRACTED_FRAMES, "Video frames extracted locally; OCR found no readable on-screen text.", digest, frame_count=len(frames))
            return _result(MediaProcessingStatus.EXTRACTED_TEXT, "Video sampled locally into bounded frames and OCR-processed; this is not full scene understanding.", digest, "\n\n".join(texts), frame_count=len(frames))
    return _result(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "No processor is registered for this media kind.", digest)


def _split_jpeg_frames(data: bytes) -> list[bytes]:
    frames, start = [], 0
    while len(frames) < MAX_VIDEO_FRAMES:
        soi = data.find(b"\xff\xd8", start)
        if soi < 0:
            break
        eoi = data.find(b"\xff\xd9", soi + 2)
        if eoi < 0:
            break
        frames.append(data[soi:eoi + 2])
        start = eoi + 2
    return frames


def _loopback_endpoint(env):
    endpoint = env.get("DW_LOCAL_VISION_MODEL_URL", "").strip()
    parsed = urlparse(endpoint)
    host = parsed.hostname or ""
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host.lower() == "localhost"
    try:
        port = parsed.port
    except ValueError:
        port = None
    if parsed.scheme != "http" or not loopback or not port or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Vision endpoint must be an explicit HTTP loopback URL with a port.")
    return endpoint


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def understand_local_image(item: MediaInput, content: bytes, prompt: str, *, env=None) -> MediaProcessingResult:
    """Ask an explicitly configured local vision-language model; never cloud-fallback."""
    env = os.environ if env is None else env
    digest, failure = _verified_content(item, content)
    if failure:
        return failure
    mime = _mime(item)
    if item.kind is not MediaKind.IMAGE or not _require_magic(mime, content):
        return _result(MediaProcessingStatus.INVALID_CONTENT, "A valid image descriptor and image bytes are required.", digest)
    dimensions, reason = _validate_image(content, mime)
    if dimensions is None:
        return _result(MediaProcessingStatus.INVALID_CONTENT, reason, digest)
    model = str(env.get("DW_LOCAL_VISION_MODEL", "")).strip()
    if not model:
        return _result(MediaProcessingStatus.MODEL_UNAVAILABLE, "No local vision-language model is configured.", digest)
    try:
        endpoint = _loopback_endpoint(env)
    except ValueError as exc:
        return _result(MediaProcessingStatus.MODEL_UNAVAILABLE, str(exc), digest)
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 4000:
        return _result(MediaProcessingStatus.INVALID_CONTENT, "A non-empty prompt up to 4000 characters is required.", digest)
    payload = {"model": model, "messages": [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": "data:" + mime + ";base64," + base64.b64encode(content).decode("ascii")}},
    ]}], "temperature": 0.1, "max_tokens": 1200}
    request = Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with build_opener(_RejectRedirects()).open(request, timeout=120) as response:
            raw = response.read(1_000_001)
        if len(raw) > 1_000_000:
            return _result(MediaProcessingStatus.PROCESSING_FAILED, "Local vision response exceeded the 1 MB limit.", digest)
        parsed = json.loads(raw.decode("utf-8"))
        answer = parsed.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not isinstance(answer, str) or not answer.strip():
            return _result(MediaProcessingStatus.PROCESSING_FAILED, "Local vision model returned no text.", digest)
        return _result(MediaProcessingStatus.EXTRACTED_TEXT, "Image understood by the configured local vision-language model.", digest, answer)
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError, IndexError, AttributeError, TypeError) as exc:
        return _result(MediaProcessingStatus.PROCESSING_FAILED, "Local vision request failed: " + type(exc).__name__, digest)


def synthesize_local_speech(text: str, *, language="id", voice=None) -> MediaProcessingResult:
    """Generate WAV bytes with offline eSpeak NG; no network or hosted TTS."""
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        return MediaProcessingResult(MediaProcessingStatus.INVALID_CONTENT, "Text must contain 1–4000 characters.")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{2,16}", language):
        return MediaProcessingResult(MediaProcessingStatus.INVALID_CONTENT, "Language code is invalid.")
    executable = shutil.which("espeak-ng") or shutil.which("espeak")
    if not executable:
        return MediaProcessingResult(MediaProcessingStatus.PROCESSOR_UNAVAILABLE, "Offline eSpeak NG is not installed; text-to-speech is BLOCKED.")
    selected_voice = voice or language
    if not re.fullmatch(r"[a-zA-Z0-9+_-]{1,32}", selected_voice):
        return MediaProcessingResult(MediaProcessingStatus.INVALID_CONTENT, "Voice identifier is invalid.")
    with tempfile.TemporaryDirectory(prefix="dw-tts-") as temp:
        target = os.path.join(temp, "speech.wav")
        output, reason = _run_local([executable, "-v", selected_voice, "-w", target, "--stdin"], input_bytes=text.encode("utf-8"), timeout=45, output_limit=1024)
        if output is None or not os.path.isfile(target):
            return MediaProcessingResult(MediaProcessingStatus.PROCESSING_FAILED, reason or "TTS did not create an audio file.")
        audio = Path(target).read_bytes()
        if len(audio) > 10 * 1024 * 1024 or not audio.startswith(b"RIFF"):
            return MediaProcessingResult(MediaProcessingStatus.PROCESSING_FAILED, "Generated WAV failed output validation.")
        return MediaProcessingResult(MediaProcessingStatus.GENERATED_AUDIO, "Speech generated locally by eSpeak NG.", content_sha256=hashlib.sha256(audio).hexdigest(), audio_bytes=audio, media_type="audio/wav")


def multimodal_runtime_status(env=None) -> dict:
    """Report installed free runtimes and explicit blockers without downloading anything."""
    env = os.environ if env is None else env
    try:
        import pypdf  # noqa: F401
        pdf = True
    except ImportError:
        pdf = False
    try:
        from PIL import Image  # noqa: F401
        pillow = True
    except ImportError:
        pillow = False
    tesseract = bool(shutil.which("tesseract"))
    ffmpeg = bool(shutil.which("ffmpeg"))
    tts = bool(shutil.which("espeak-ng") or shutil.which("espeak"))
    whisper_binary = bool(shutil.which("whisper-cli") or shutil.which("main"))
    model_path = env.get("DW_WHISPER_MODEL_PATH", "")
    whisper_model = bool(model_path) and os.path.isfile(model_path) and not os.path.islink(model_path)
    vision_configured = bool(env.get("DW_LOCAL_VISION_MODEL")) and bool(env.get("DW_LOCAL_VISION_MODEL_URL"))
    vision_loopback = False
    if vision_configured:
        try:
            _loopback_endpoint(env)
            vision_loopback = True
        except ValueError:
            pass
    capabilities = {
        "pdf_text_extraction": {"status": "READY" if pdf else "BLOCKED", "runtime": "pypdf"},
        "image_ocr": {"status": "READY" if pillow and tesseract else "BLOCKED", "runtime": "Pillow + Tesseract"},
        "speech_to_text": {"status": "READY" if ffmpeg and whisper_binary and whisper_model else "BLOCKED", "runtime": "FFmpeg + whisper.cpp + local model"},
        "text_to_speech": {"status": "READY" if tts else "BLOCKED", "runtime": "eSpeak NG"},
        "local_vision_understanding": {"status": "CONFIGURED" if pillow and vision_loopback else "BLOCKED", "runtime": "Pillow + loopback vision-language model"},
        "video_frame_ocr": {"status": "READY" if ffmpeg and pillow and tesseract else "BLOCKED", "runtime": "FFmpeg + Pillow + Tesseract"},
    }
    return {"backend_policy": "local_only", "network_fallback": False, "automatic_model_download": False, "capabilities": capabilities, "all_capabilities_ready": all(value["status"] == "READY" for value in capabilities.values())}
