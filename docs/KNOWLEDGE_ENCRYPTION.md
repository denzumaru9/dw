# DW Local Knowledge Encryption

DW encrypts every knowledge item's content and descriptive metadata in the local SQLite database using AES-256-GCM.

## Key setup

Generate a fresh 32-byte key locally and store it only in the runtime's private environment or secret manager:

```bash
python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
export DW_KNOWLEDGE_ENCRYPTION_KEY="<generated-base64-key>"
```

Do not commit the key, put it in SQLite, paste it into chat, or add it to workflow files. In Codespaces, configure it as a Codespaces secret and expose it to the workspace environment. A GitHub Actions test key is synthetic and must never be reused for real data.

## Owner scope and consent

- Every knowledge record carries an owner_scope and an owner_consented flag. New records are written only after explicit consent and are bound to the store's owner scope.
- The default local scope is local-owner. Set DW_KNOWLEDGE_OWNER_SCOPE consistently for the DW runtime when an installation needs a distinct local scope; the value is a non-secret partition label, not an authentication credential.
- KnowledgeStore reads, relevance search, and export require both the active owner scope and explicit consent. Deletion, retention pruning, and capacity accounting are restricted to the active owner scope; deletion and pruning remain available for records whose consent has been revoked.
- Technical prompt retrieval applies the same owner-scope and consent filters before decrypting/searching. Missing scope metadata, a missing key, or an invalid key does not expose private records.
- When an older database first gains the owner-scope column, existing records are assigned to the configured local scope. Existing rows receive consent state 1 because the prior remember API required explicit consent before insertion. New database rows default to unconsented (0); only the consent-gated remember API writes consent state 1.
- Owner scope is a logical partition inside a private local database. It does not replace OS filesystem permissions or provide multi-tenant authentication for a shared/untrusted host.

## Format and behavior

- AES-256-GCM with a fresh 96-bit nonce for each record.
- Per-record associated data binds content ciphertext to its knowledge item ID and metadata ciphertext to a separate item-ID metadata context.
- The database stores versioned `dwenc:v1:` ciphertext envelopes for both content and descriptive metadata. The append-only journal stores only item IDs, owner-scope/consent/retention facts, and content SHA-256 digests.
- Missing, malformed, or incorrect keys fail closed. DW does not silently fall back to plaintext.
- Existing plaintext records are migrated in one SQLite transaction after their existing SHA-256 digest is verified. If verification fails, migration stops and leaves the original record unchanged.
- Searches decrypt and authenticate both content and descriptive metadata before matching them. Tampered ciphertext or a wrong key raises a storage error.
- Local key rotation is available through `KnowledgeStore.rotate_encryption_key(new_key)`. It authenticates and digest-checks every existing content record, authenticates metadata, and re-encrypts both in one SQLite transaction. Its journal events record only the number of records, never keys or plaintext.
- Encrypted backups are not included.

## Operational cautions

Keep the current key in a secure secret manager. Losing it makes encrypted knowledge unrecoverable. Do not use a test key for real data.

For key rotation, stop every other DW process that can access the database. Keep both keys available in a secure secret manager, invoke `rotate_encryption_key(new_key)` from the controlled maintenance process, and only after it succeeds replace `DW_KNOWLEDGE_ENCRYPTION_KEY` with the new key before restarting DW. If the method reports that rotation committed but the completion-audit append failed, the database already uses the new key; the runtime must use that key. Never run rotation concurrently with other DW writers.

The migration encrypts the active SQLite database. It cannot guarantee removal of plaintext from older external backups, filesystem snapshots, storage-device remanence, or copies made before migration. Deleting an item likewise does not guarantee deletion from external snapshots. Treat old backups as plaintext-sensitive until their retention expires or they are securely handled.

Content and descriptive metadata (category, tags, provenance, source identifiers, source version, and confidence) are encrypted. Operational fields remain visible in SQLite: item IDs, timestamps/expiry, owner_scope, owner_consented, and content SHA-256 digests. Digests can reveal equality and should not be treated as secret-safe. Do not store credentials, secrets, or highly sensitive personal information in the knowledge store.
