import base64
import unittest

from dw_memory_service.encryption import EncryptionError, EncryptionKeyring


class EncryptionKeyringTests(unittest.TestCase):
    def setUp(self):
        self.old_key = bytes(range(32))
        self.new_key = bytes(range(32, 64))
        self.aad = {
            "event_id": "00000000-0000-4000-8000-000000000301",
            "installation_id": "install-01",
            "owner_id": "owner-01",
            "local_sequence": 4,
            "event_type": "engineering_task",
            "schema_version": 1,
        }
        self.payload = {"task_id": "task-01", "status": "completed"}

    def test_encrypts_and_decrypts_payload_with_authenticated_metadata(self):
        keyring = EncryptionKeyring({"enc-v1": self.old_key}, "enc-v1")
        encrypted = keyring.encrypt(self.payload, self.aad)
        self.assertEqual(encrypted.key_id, "enc-v1")
        self.assertEqual(len(encrypted.nonce), 12)
        self.assertNotIn(b"completed", encrypted.ciphertext)
        self.assertEqual(
            keyring.decrypt(encrypted.ciphertext, encrypted.nonce, encrypted.key_id,
                            self.aad, encrypted.payload_digest),
            self.payload,
        )

    def test_rejects_ciphertext_tampering_wrong_aad_and_unknown_key(self):
        keyring = EncryptionKeyring({"enc-v1": self.old_key}, "enc-v1")
        encrypted = keyring.encrypt(self.payload, self.aad)
        tampered = encrypted.ciphertext[:-1] + bytes([encrypted.ciphertext[-1] ^ 1])
        with self.assertRaises(EncryptionError):
            keyring.decrypt(tampered, encrypted.nonce, "enc-v1", self.aad, encrypted.payload_digest)
        with self.assertRaises(EncryptionError):
            keyring.decrypt(encrypted.ciphertext, encrypted.nonce, "enc-v1",
                            {**self.aad, "owner_id": "owner-02"}, encrypted.payload_digest)
        with self.assertRaises(EncryptionError):
            keyring.decrypt(encrypted.ciphertext, encrypted.nonce, "enc-v2", self.aad, encrypted.payload_digest)

    def test_old_key_remains_decryptable_during_rotation_overlap(self):
        old_ring = EncryptionKeyring({"enc-v1": self.old_key}, "enc-v1")
        encrypted = old_ring.encrypt(self.payload, self.aad)
        rotating_ring = EncryptionKeyring(
            {"enc-v1": self.old_key, "enc-v2": self.new_key}, "enc-v2"
        )
        self.assertEqual(
            rotating_ring.decrypt(encrypted.ciphertext, encrypted.nonce, encrypted.key_id,
                                 self.aad, encrypted.payload_digest),
            self.payload,
        )
        new_encrypted = rotating_ring.encrypt(self.payload, self.aad)
        self.assertEqual(new_encrypted.key_id, "enc-v2")

    def test_environment_keyring_requires_valid_32_byte_base64_keys(self):
        encoded = base64.b64encode(self.old_key).decode("ascii")
        keyring = EncryptionKeyring.from_env(
            '{"enc-v1":"' + encoded + '"}', "enc-v1"
        )
        self.assertEqual(keyring.active_key_id, "enc-v1")
        with self.assertRaises(EncryptionError):
            EncryptionKeyring.from_env('{"enc-v1":"not-base64"}', "enc-v1")
        with self.assertRaises(EncryptionError):
            EncryptionKeyring.from_env('{"enc-v1":"' + encoded + '"}', "missing")


if __name__ == "__main__":
    unittest.main()
