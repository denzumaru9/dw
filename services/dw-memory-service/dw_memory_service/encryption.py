"""AES-256-GCM encryption for hosted memory payloads."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass
from typing import Any, Mapping

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .contracts import canonical_json


class EncryptionError(ValueError):
    """Raised when payload encryption/decryption cannot be trusted."""


@dataclass(frozen=True)
class EncryptedPayload:
    ciphertext: bytes
    nonce: bytes
    key_id: str
    payload_digest: str


class EncryptionKeyring:
    def __init__(self, keys: Mapping[str, bytes], active_key_id: str):
        if not isinstance(keys, Mapping) or not 1 <= len(keys) <= 8:
            raise EncryptionError("Encryption keyring is invalid.")
        clean: dict[str, bytes] = {}
        for key_id, key in keys.items():
            if (
                not isinstance(key_id, str)
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", key_id)
                or not isinstance(key, bytes)
                or len(key) != 32
            ):
                raise EncryptionError("Encryption keyring is invalid.")
            clean[key_id] = key
        if active_key_id not in clean:
            raise EncryptionError("Active encryption key is unavailable.")
        self._keys = clean
        self.active_key_id = active_key_id

    @classmethod
    def from_env(cls, raw_json: str | None, active_key_id: str | None) -> "EncryptionKeyring":
        if not raw_json or len(raw_json) > 16_384 or not active_key_id:
            raise EncryptionError("Encryption keyring is unavailable.")
        try:
            parsed = json.loads(raw_json)
            if not isinstance(parsed, dict):
                raise ValueError("keyring must be an object")
            keys = {
                key_id: base64.b64decode(value, validate=True)
                for key_id, value in parsed.items()
                if isinstance(key_id, str) and isinstance(value, str)
            }
        except (ValueError, TypeError) as exc:
            raise EncryptionError("Encryption keyring is invalid.") from exc
        if len(keys) != len(parsed):
            raise EncryptionError("Encryption keyring is invalid.")
        return cls(keys, active_key_id)

    def encrypt(self, payload: Mapping[str, Any], associated_data: Mapping[str, Any]) -> EncryptedPayload:
        if not isinstance(payload, Mapping) or not isinstance(associated_data, Mapping):
            raise EncryptionError("Payload and associated metadata must be objects.")
        try:
            plaintext = canonical_json(dict(payload)).encode("utf-8")
            aad = canonical_json(dict(associated_data)).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise EncryptionError("Payload is not valid canonical JSON.") from exc
        nonce = os.urandom(12)
        key_id = self.active_key_id
        ciphertext = AESGCM(self._keys[key_id]).encrypt(nonce, plaintext, aad)
        return EncryptedPayload(
            ciphertext=ciphertext,
            nonce=nonce,
            key_id=key_id,
            payload_digest=hashlib.sha256(plaintext).hexdigest(),
        )

    def decrypt(
        self,
        ciphertext: bytes,
        nonce: bytes,
        key_id: str,
        associated_data: Mapping[str, Any],
        expected_digest: str,
    ) -> dict[str, Any]:
        key = self._keys.get(key_id)
        if key is None or not isinstance(ciphertext, bytes) or not isinstance(nonce, bytes) or len(nonce) != 12:
            raise EncryptionError("Encrypted payload metadata is invalid.")
        if not isinstance(expected_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_digest):
            raise EncryptionError("Encrypted payload digest is invalid.")
        try:
            aad = canonical_json(dict(associated_data)).encode("utf-8")
            plaintext = AESGCM(key).decrypt(nonce, ciphertext, aad)
            actual_digest = hashlib.sha256(plaintext).hexdigest()
            if not hmac.compare_digest(actual_digest, expected_digest):
                raise EncryptionError("Encrypted payload digest mismatch.")
            parsed = json.loads(plaintext.decode("utf-8"))
            if not isinstance(parsed, dict):
                raise EncryptionError("Decrypted payload is not an object.")
            return parsed
        except (InvalidTag, UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            if isinstance(exc, EncryptionError):
                raise
            raise EncryptionError("Encrypted payload authentication failed.") from exc
