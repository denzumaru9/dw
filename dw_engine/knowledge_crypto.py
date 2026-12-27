"""Versioned AES-GCM encryption with HKDF domain separation for DW knowledge."""
from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


class KnowledgeCipherError(ValueError):
    """Encrypted knowledge could not be authenticated or decoded."""


class KnowledgeCipher:
    """AES-256-GCM with purpose-specific HKDF keys and authenticated envelopes."""

    PREFIX = "dwenc:v2:"
    LEGACY_PREFIX = "dwenc:v1:"
    MEK_ENV = "DW_KNOWLEDGE_MASTER_KEY"
    LEGACY_KEY_ENV = "DW_KNOWLEDGE_ENCRYPTION_KEY"
    KEY_ENV = MEK_ENV
    NONCE_BYTES = 12
    KEY_BYTES = 32
    HKDF_SALT = b"dw/knowledge/at-rest/hkdf-sha256/v2"
    PURPOSES = frozenset({"content", "metadata", "backup"})

    def __init__(self, key: bytes):
        if not isinstance(key, bytes) or len(key) != self.KEY_BYTES:
            raise ValueError("DW knowledge master key must be exactly 32 bytes.")
        self._mek = bytes(key)
        # v1 compatibility only: legacy envelopes used the supplied key directly.
        self._legacy_aead = AESGCM(self._mek)
        self._aeads = {
            purpose: AESGCM(self.derive_key(purpose))
            for purpose in self.PURPOSES
        }

    @classmethod
    def _decode_key(cls, configured: bytes | str) -> bytes:
        if isinstance(configured, str):
            try:
                raw = base64.b64decode(
                    configured.encode("ascii"), altchars=b"-_", validate=True
                )
            except (UnicodeEncodeError, ValueError) as exc:
                raise ValueError("DW knowledge master key must be valid base64.") from exc
        elif isinstance(configured, bytes):
            raw = configured
        else:
            raise ValueError("DW knowledge master key must be base64 text or 32 raw bytes.")
        if len(raw) != cls.KEY_BYTES:
            raise ValueError("DW knowledge master key must decode to exactly 32 bytes.")
        return raw

    @classmethod
    def from_config(cls, key: bytes | str | None = None) -> "KnowledgeCipher":
        configured = key
        if configured is None:
            configured = os.environ.get(cls.MEK_ENV)
            if configured in (None, ""):
                # Backward-compatible variable name; its value is treated as the MEK.
                configured = os.environ.get(cls.LEGACY_KEY_ENV)
        if configured is None or configured == "":
            raise ValueError(
                "Local knowledge encryption is required. Configure "
                "DW_KNOWLEDGE_MASTER_KEY with a base64-encoded 32-byte MEK."
            )
        return cls(cls._decode_key(configured))

    def derive_key(self, purpose: str) -> bytes:
        if purpose not in self.PURPOSES:
            raise ValueError("Unknown DW knowledge key-derivation domain.")
        return HKDF(
            algorithm=hashes.SHA256(),
            length=self.KEY_BYTES,
            salt=self.HKDF_SALT,
            info=("dw/knowledge/" + purpose + "/v2").encode("ascii"),
        ).derive(self._mek)

    @classmethod
    def is_encrypted(cls, value: object) -> bool:
        return isinstance(value, str) and value.startswith(
            (cls.PREFIX, cls.LEGACY_PREFIX)
        )

    @staticmethod
    def _aad(item_id: str) -> bytes:
        # Exact v1 AAD retained for authenticated legacy reads.
        return ("dw-knowledge:v1:" + str(item_id)).encode("utf-8")

    @staticmethod
    def _v2_aad(item_id: str, purpose: str) -> bytes:
        return ("dw-knowledge:v2:" + purpose + ":" + str(item_id)).encode("utf-8")

    def encrypt(self, item_id: str, plaintext: str, *, purpose: str = "content") -> str:
        if not isinstance(plaintext, str):
            raise TypeError("Knowledge plaintext must be text.")
        if purpose not in self.PURPOSES:
            raise ValueError("Unknown DW knowledge encryption domain.")
        nonce = os.urandom(self.NONCE_BYTES)
        ciphertext = self._aeads[purpose].encrypt(
            nonce, plaintext.encode("utf-8"), self._v2_aad(item_id, purpose)
        )
        token = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
        return self.PREFIX + token

    def decrypt(
        self, item_id: str, stored: str, *, purpose: str = "content"
    ) -> str:
        if not self.is_encrypted(stored):
            raise KnowledgeCipherError("Knowledge record is not encrypted.")
        if purpose not in self.PURPOSES:
            raise KnowledgeCipherError("Unknown DW knowledge encryption domain.")
        try:
            if stored.startswith(self.LEGACY_PREFIX):
                prefix = self.LEGACY_PREFIX
                aead = self._legacy_aead
                aad = self._aad(item_id)
            else:
                prefix = self.PREFIX
                aead = self._aeads[purpose]
                aad = self._v2_aad(item_id, purpose)
            raw = base64.b64decode(
                stored[len(prefix):].encode("ascii"),
                altchars=b"-_", validate=True,
            )
            if len(raw) < self.NONCE_BYTES + 16:
                raise KnowledgeCipherError("Encrypted knowledge payload is truncated.")
            plaintext = aead.decrypt(raw[:self.NONCE_BYTES], raw[self.NONCE_BYTES:], aad)
            return plaintext.decode("utf-8")
        except (UnicodeEncodeError, ValueError, InvalidTag, UnicodeDecodeError) as exc:
            raise KnowledgeCipherError("Encrypted knowledge authentication failed.") from exc
