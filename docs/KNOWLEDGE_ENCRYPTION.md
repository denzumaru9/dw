# DW Local Knowledge Encryption

DW encrypts every knowledge item's content and descriptive metadata in the local SQLite database using AES-256-GCM. This protects those fields at rest; it does not encrypt every operational column or external copy.

## Current key contract and owner key decision

The runtime uses a stable, owner-held 32-byte Master Encryption Key (MEK), separate from the login/authentication token. Login tokens can expire or rotate and must never be used as the persistent encryption key. The supported runtime configuration is either `DW_KNOWLEDGE_ENCRYPTION_KEY` containing base64 for exactly 32 bytes, or an owner-local MEK file selected by `DW_KNOWLEDGE_MEK_FILE` (default: `~/.config/dw/knowledge.mek`). Raw bytes are accepted by the internal Python API, not as a shell environment string.

HKDF-SHA-256 derives purpose-separated content, metadata, and backup keys from the MEK. Do not assume that `DW_KNOWLEDGE_MASTER_KEY` is supported. Do not substitute the login token or silently generate a replacement key.

**Owner-data migration remains deliberately deferred.** The owner-local MEK has since been provisioned and verified in the Codespace runtime. The actual local KnowledgeStore was initialized through the Runtime composition root at its private database path; integrity verification passed, the database contained zero knowledge records, and an encrypted backup snapshot was created successfully. Because the database was newly initialized and empty, no legacy plaintext-record migration was performed. No restore was run against the primary database. Do not rotate, replace, or use the real key for ordinary tests. Use synthetic keys and temporary databases for repository validation.

Generate the MEK locally with `python scripts/dw_knowledge_key.py init`, store it in the owner-controlled local file with restrictive permissions, and keep a separate recovery copy in an owner-controlled secure location. The command does not print the key. Never commit, log, place the MEK in SQLite, paste it into chat, or send it to a service. Loss of the MEK makes the encrypted data unrecoverable. The login token remains a separate authentication credential.

## Local database filesystem boundary

The local knowledge database path is checked component by component with
`lstat` before use. Existing symlink components in the path are rejected,
including non-immediate ancestor directories, and explicit `..` traversal
components are rejected rather than normalized away. `KnowledgeStore`
revalidates the path on each SQLite connection; read-only technical retrieval
also validates the path immediately before opening the database.

These checks are defense in depth for the configured local path, not a
substitute for operating-system ownership and permissions. Keep the database
and its parent directory private to the DW owner. Path validation and opening
are separate filesystem operations, so this implementation does not claim
race-free protection against a hostile process that can concurrently modify
the containing directory. Do not place the database in a directory writable
by untrusted users.

Regression tests use synthetic data and temporary directories to cover
symlinked database files, immediate and nested symlink ancestors, traversal
components, and replacement of a database path after store initialization.
No real owner database is needed for these tests.

## Current implementation test fixtures

Tests use synthetic 32-byte keys and temporary SQLite databases. A GitHub Actions test key is synthetic and must never be reused for real data. Never put a real key in workflow files or repository configuration.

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
- New database writes use versioned `dwenc:v2:` ciphertext envelopes for content and descriptive metadata. Authenticated `dwenc:v1:` records are supported only for the transactional migration to v2. The append-only journal stores only item IDs, owner-scope/consent/retention facts, and content SHA-256 digests.
- Missing, malformed, or incorrect keys fail closed. DW does not silently fall back to plaintext.
- Existing plaintext records are migrated in one SQLite transaction after their existing SHA-256 digest is verified. If verification fails, migration stops and leaves the original record unchanged.
- Searches decrypt and authenticate both content and descriptive metadata before matching them. Tampered ciphertext or a wrong key raises a storage error.
- Local key rotation is available through `KnowledgeStore.rotate_encryption_key(new_key)`. It authenticates and digest-checks every existing content record, authenticates metadata, and re-encrypts both in one SQLite transaction. Its journal events record only the number of records, never keys or plaintext.
- Encrypted backups are provided by `dw_engine.knowledge_backup`; see the HKDF/runtime MEK section below.

## Operational cautions

The runtime requires the same MEK to reopen an encrypted database and derive its purpose-specific keys. Losing that key makes the data unrecoverable. Do not use a test key for real data. The owner must explicitly provision the local MEK before first use. The runtime refuses to generate a replacement implicitly; key readiness must be checked in each target runtime.

For any future controlled key rotation, stop every other DW process that can access the database. Keep both keys available in a secure owner-controlled location, invoke `rotate_encryption_key(new_key)` from the controlled maintenance process, and only after it succeeds update the runtime key configuration before restarting DW. If the method reports that rotation committed but the completion-audit append failed, the database already uses the new key; the runtime must use that key. Never run rotation concurrently with other DW writers. This procedure is documentation of the current low-level API, not authorization to rotate the owner's key or modify the real database.

The migration encrypts the active SQLite database. It cannot guarantee removal of plaintext from older external backups, filesystem snapshots, storage-device remanence, or copies made before migration. Deleting an item likewise does not guarantee deletion from external snapshots. Treat old backups as plaintext-sensitive until their retention expires or they are securely handled. Hosted D1 migration remains outside this implementation scope; encrypted local backup creation is now implemented.

Content and descriptive metadata (category, tags, provenance, source identifiers, source version, and confidence) are encrypted. Operational fields remain visible in SQLite: item IDs, timestamps/expiry, owner_scope, owner_consented, and content SHA-256 digests. Digests can reveal equality and should not be treated as secret-safe. Do not store credentials, secrets, or highly sensitive personal information in the knowledge store.


## HKDF, runtime MEK, and encrypted backup v2

- New writes use versioned `dwenc:v2:` AES-256-GCM envelopes. HKDF-SHA-256 derives independent 32-byte content and metadata keys from the 32-byte MEK, using distinct fixed `info` labels and a versioned salt. AAD binds the purpose, format version, and record identifier.
- Existing `dwenc:v1:` content and metadata remain readable only to support an authenticated in-place migration. On the next local store open, legacy records are decrypted with the original MEK/AAD and rewritten to v2 inside the existing SQLite migration transaction. A failed authentication or digest check aborts the migration.
- Runtime key resolution order: explicit `DW_KNOWLEDGE_ENCRYPTION_KEY` (base64-encoded 32-byte MEK), otherwise the owner-local file at `~/.config/dw/knowledge.mek` or the absolute path in `DW_KNOWLEDGE_MEK_FILE`. Runtime never generates a replacement key implicitly.
- Provision a key once with `python scripts/dw_knowledge_key.py init`; verify availability with `python scripts/dw_knowledge_key.py check`. The command does not print the key. The MEK file is created with mode 0600 in a mode-0700 directory, refuses overwrite, and rejects symlink path components. Back up the MEK separately in an owner-controlled secure location; the encrypted database backup cannot recover a lost MEK.
- `dw_engine.knowledge_backup` creates a consistent SQLite snapshot using SQLite's backup API, encrypts it with an independently HKDF-derived backup key and AES-256-GCM, authenticates a versioned envelope, and writes it without overwriting an existing backup. Backup and restore paths must be absolute, traversal-free, symlink-free, and in private directories. Restore verifies the SQLite integrity check and refuses an existing target unless `overwrite=True` is explicitly supplied.

- Create an encrypted local snapshot with `python scripts/dw_knowledge_backup.py create --database /absolute/path/knowledge.sqlite3 --output /absolute/private/path/knowledge.dwbackup`. The backup command requires the already-provisioned runtime MEK and refuses to overwrite an existing backup.
- Restore CLI syntax is `python scripts/dw_knowledge_backup.py restore --input /absolute/path/knowledge.dwbackup --target /absolute/private/path/knowledge.sqlite3`; add `--overwrite` only for the explicit disposable restore acceptance in `tesdw`. Never use the overwrite option against the primary DW database in this project work.

- Restore acceptance must be performed only in the isolated `denzumaru9/tesdw` repository with disposable synthetic databases. Do not run restore against the primary `dw` database, D1/hosted data, production, or owner data as part of this work.
- The owner-local runtime reads the already-provisioned MEK only when opening the encrypted store or creating its encrypted backup. This verification did not rotate, replace, print, or disclose the key. Existing real databases are not migrated by CI; migration behavior is covered with synthetic temporary fixtures.
