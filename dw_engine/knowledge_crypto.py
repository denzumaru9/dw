"""Authenticated encryption for DW's local knowledge payloads."""
from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class KnowledgeCipherError(ValueError):
    """Encrypted knowledge could not be authenticated or decoded."""


class KnowledgeCipher:
    """AES-256-GCM field encryption with per-record associated data."""

    PREFIX = "dwenc:v1:"
    KEY_ENV = "DW_KNOWLEDGE_ENCRYPTION_KEY"
    NONCE_BYTES = 12
    KEY_BYTES = 32

    def __init__(self, key: bytes):
        if not isinstance(key, bytes) or len(key) != self.KEY_BYTES:
            raise ValueError("DW knowledge encryption key must be exactly 32 bytes.")
        self._aead = AESGCM(key)

    @classmethod
    def from_config(cls, key: bytes | str | None = None) -> "KnowledgeCipher":
        configured = os.environ.get(cls.KEY_ENV) if key is None else key
        if configured is None or configured == "":
            raise ValueError(
                "Local knowledge encryption is required. Configure "
                "DW_KNOWLEDGE_ENCRYPTION_KEY with a base64-encoded 32-byte key."
            )
        if isinstance(configured, str):
            try:
                raw = base64.b64decode(configured.encode("ascii"), altchars=b"-_", validate=True)
            except (UnicodeEncodeError, ValueError) as exc:
                raise ValueError("DW_KNOWLEDGE_ENCRYPTION_KEY must be valid base64.") from exc
        elif isinstance(configured, bytes):
            raw = configured
        else:
            raise ValueError("DW_KNOWLEDGE_ENCRYPTION_KEY must be base64 text or 32 raw bytes.")
        return cls(raw)

    @classmethod
    def is_encrypted(cls, value: object) -> bool:
        return isinstance(value, str) and value.startswith(cls.PREFIX)

    @staticmethod
    def _aad(item_id: str) -> bytes:
        return ("dw-knowledge:v1:" + str(item_id)).encode("utf-8")

    def encrypt(self, item_id: str, plaintext: str) -> str:
        if not isinstance(plaintext, str):
            raise TypeError("Knowledge plaintext must be text.")
        nonce = os.urandom(self.NONCE_BYTES)
        ciphertext = self._aead.encrypt(nonce, plaintext.encode("utf-8"), self._aad(item_id))
        token = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
        return self.PREFIX + token

    def decrypt(self, item_id: str, stored: str) -> str:
        if not self.is_encrypted(stored):
            raise KnowledgeCipherError("Knowledge record is not encrypted.")
        try:
            raw = base64.b64decode(stored[len(self.PREFIX):].encode("ascii"), altchars=b"-_", validate=True)
            if len(raw) < self.NONCE_BYTES + 16:
                raise KnowledgeCipherError("Encrypted knowledge payload is truncated.")
            plaintext = self._aead.decrypt(
                raw[:self.NONCE_BYTES], raw[self.NONCE_BYTES:], self._aad(item_id)
            )
            return plaintext.decode("utf-8")
        except (UnicodeEncodeError, ValueError, InvalidTag, UnicodeDecodeError) as exc:
            raise KnowledgeCipherError("Encrypted knowledge authentication failed.") from exc
