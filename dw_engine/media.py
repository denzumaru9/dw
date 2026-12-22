"""Privacy-first multimodal intake contracts.

This module validates metadata only. It does not open files, fetch URLs, upload
content, retain media, or invoke a model; those actions require separate adapters
and explicit owner consent.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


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
    # Video remains deliberately unavailable until image/audio pipelines and
    # a zero-cost processing runtime have been accepted.
    MediaKind.VIDEO: 0,
}
_MIME = {
    MediaKind.IMAGE: {"image/jpeg", "image/png", "image/webp"},
    MediaKind.DOCUMENT: {"application/pdf", "text/plain", "text/markdown"},
    MediaKind.AUDIO: {"audio/wav", "audio/mpeg", "audio/ogg", "audio/mp4"},
    MediaKind.VIDEO: set(),
}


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
    mime = item.content_type.split(";", 1)[0].strip().lower()
    if mime not in _MIME[item.kind]:
        return MediaIntakeResult(MediaStatus.UNSUPPORTED, "This media format is not supported.")
    limit = _LIMITS[item.kind]
    if limit == 0:
        return MediaIntakeResult(MediaStatus.UNSUPPORTED, "Video processing is not enabled in this release.")
    if item.size_bytes > limit:
        return MediaIntakeResult(MediaStatus.TOO_LARGE, "Media exceeds the configured size limit.", limit)
    if item.owner_consented is not True:
        return MediaIntakeResult(MediaStatus.CONSENT_REQUIRED, "Owner consent is required before media processing.", limit)
    return MediaIntakeResult(
        MediaStatus.ACCEPTED_FOR_LOCAL_PROCESSING,
        "Metadata accepted; a separate local processor must still verify the digest and handle the content.",
        limit,
    )
