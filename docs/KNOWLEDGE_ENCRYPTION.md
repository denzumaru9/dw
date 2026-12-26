# DW Local Knowledge Encryption

DW encrypts every knowledge item's content in the local SQLite database using AES-256-GCM.

## Key setup

Generate a fresh 32-byte key locally and store it only in the runtime's private environment or secret manager:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
export DW_KNOWLEDGE_ENCRYPTION_KEY="<generated-base64-key>"
```

Do not commit the key, put it in SQLite, paste it into chat, or add it to workflow files. In Codespaces, configure it as a Codespaces secret and expose it to the workspace environment. A GitHub Actions test key is synthetic and must never be reused for real data.

## Format and behavior

- AES-256-GCM with a fresh 96-bit nonce for each record.
- Per-record associated data binds ciphertext to its knowledge item ID.
- The database stores a versioned `dwenc:v1:` ciphertext envelope; the append-only journal continues to store metadata and SHA-256 digests only.
- Missing, malformed, or incorrect keys fail closed. DW does not silently fall back to plaintext.
- Existing plaintext records are migrated in one SQLite transaction after their existing SHA-256 digest is verified. If verification fails, migration stops and leaves the original record unchanged.
- Searches decrypt and authenticate records before matching them. Tampered ciphertext or a wrong key raises a storage error.
- Key rotation and encrypted backups are not part of this first implementation.

## Operational cautions

Keep an independent secure copy of the key. Losing it makes encrypted knowledge unrecoverable. Changing it without a migration/rotation procedure makes existing knowledge unavailable. Do not use a test key for real data.

The migration encrypts the active SQLite database. It cannot guarantee removal of plaintext from older external backups, filesystem snapshots, storage-device remanence, or copies made before migration. Deleting an item likewise does not guarantee deletion from external snapshots. Treat old backups as plaintext-sensitive until their retention expires or they are securely handled.

Only knowledge content is encrypted in this version. SQLite metadata such as item IDs, category, tags, provenance, timestamps, source identifiers, and content digests remains visible. Do not store credentials, secrets, or highly sensitive personal information in the knowledge store.
