"""Versioned AES-256-GCM encryption with HKDF domain separation."""
from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .knowledge_key import load_runtime_mek


class KnowledgeCipherError(ValueError):
    """Encrypted knowledge could not be authenticated or decoded."""


class KnowledgeCipher:
    """AES-256-GCM using purpose-specific keys derived from a local MEK."""

    PREFIX = "dwenc:v2:"
    LEGACY_PREFIX = "dwenc:v1:"
    KEY_ENV = "DW_KNOWLEDGE_ENCRYPTION_KEY"
    NONCE_BYTES = 12
    KEY_BYTES = 32
    HKDF_SALT = b"dw-knowledge-hkdf-sha256-v2"
    CONTENT_INFO = b"dw/knowledge/content/aes-256-gcm/v2"
    METADATA_INFO = b"dw/knowledge/metadata/aes-256-gcm/v2"

    def __init__(self, key: bytes):
        if not isinstance(key, bytes) or len(key) != self.KEY_BYTES:
            raise ValueError("DW knowledge MEK must be exactly 32 bytes.")
        self._mek = bytes(key)
        self._content_key = self._derive(self.CONTENT_INFO)
        self._metadata_key = self._derive(self.METADATA_INFO)
        self._content_aead = AESGCM(self._content_key)
        self._metadata_aead = AESGCM(self._metadata_key)
        self._legacy_aead = AESGCM(self._mek)

    def _derive(self, info: bytes) -> bytes:
        return HKDF(
            algorithm=hashes.SHA256(),
            length=self.KEY_BYTES,
            salt=self.HKDF_SALT,
            info=info,
        ).derive(self._mek)

    @classmethod
    def from_config(cls, key: bytes | str | None = None) -> "KnowledgeCipher":
        if key is None:
            configured = os.environ.get(cls.KEY_ENV)
            if configured is None or configured == "":
                try:
                    return cls(load_runtime_mek())
                except FileNotFoundError as exc:
                    raise ValueError(
                        "Local knowledge encryption is required. Provision the owner-local MEK "
                        "with python scripts/dw_knowledge_key.py init."
                    ) from exc
        else:
            configured = key
            if configured == "":
                raise ValueError("Local knowledge encryption is required; an explicitly supplied MEK cannot be empty.")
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
        return isinstance(value, str) and value.startswith((cls.PREFIX, cls.LEGACY_PREFIX))

    @classmethod
    def is_current_encrypted(cls, value: object) -> bool:
        return isinstance(value, str) and value.startswith(cls.PREFIX)

    @staticmethod
    def _aad(item_id: str, purpose: str = "content") -> bytes:
        return ("dw-knowledge:" + purpose + ":v2:" + str(item_id)).encode("utf-8")

    @staticmethod
    def _legacy_aad(item_id: str) -> bytes:
        return ("dw-knowledge:v1:" + str(item_id)).encode("utf-8")

    def _encrypt(self, aead: AESGCM, purpose: str, item_id: str, plaintext: str) -> str:
        if not isinstance(plaintext, str):
            raise TypeError("Knowledge plaintext must be text.")
        nonce = os.urandom(self.NONCE_BYTES)
        ciphertext = aead.encrypt(nonce, plaintext.encode("utf-8"), self._aad(item_id, purpose))
        token = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
        return self.PREFIX + token

    def _decrypt(self, aead: AESGCM, purpose: str, item_id: str, stored: str) -> str:
        if not self.is_encrypted(stored):
            raise KnowledgeCipherError("Knowledge record is not encrypted.")
        try:
            raw = base64.b64decode(stored.split(":", 2)[2].encode("ascii"), altchars=b"-_", validate=True)
            if len(raw) < self.NONCE_BYTES + 16:
                raise KnowledgeCipherError("Encrypted knowledge payload is truncated.")
            if stored.startswith(self.LEGACY_PREFIX):
                plaintext = self._legacy_aead.decrypt(
                    raw[:self.NONCE_BYTES], raw[self.NONCE_BYTES:], self._legacy_aad(item_id)
                )
            else:
                plaintext = aead.decrypt(
                    raw[:self.NONCE_BYTES], raw[self.NONCE_BYTES:], self._aad(item_id, purpose)
                )
            return plaintext.decode("utf-8")
        except (UnicodeEncodeError, ValueError, InvalidTag, UnicodeDecodeError) as exc:
            raise KnowledgeCipherError("Encrypted knowledge authentication failed.") from exc

    def encrypt(self, item_id: str, plaintext: str) -> str:
        return self._encrypt(self._content_aead, "content", item_id, plaintext)

    def decrypt(self, item_id: str, stored: str) -> str:
        return self._decrypt(self._content_aead, "content", item_id, stored)

    def encrypt_metadata(self, item_id: str, plaintext: str) -> str:
        return self._encrypt(self._metadata_aead, "metadata", item_id, plaintext)

    def decrypt_metadata(self, item_id: str, stored: str) -> str:
        if isinstance(stored, str) and stored.startswith(self.LEGACY_PREFIX):
            return self._decrypt(self._legacy_aead, "legacy-metadata", item_id + ":metadata", stored)
        return self._decrypt(self._metadata_aead, "metadata", item_id, stored)
