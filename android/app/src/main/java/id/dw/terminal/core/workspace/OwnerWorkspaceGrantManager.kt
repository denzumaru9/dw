package id.dw.terminal.core.workspace

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.result.contract.ActivityResultContract
import android.provider.DocumentsContract
import id.dw.terminal.core.crypto.AndroidCoreCrypto
import id.dw.terminal.core.policy.PhoneCoreGovernance
import org.json.JSONArray
import java.io.ByteArrayOutputStream
import java.security.MessageDigest

data class WorkspaceTreeSelection(val uri: Uri, val grantedFlags: Int)

class OwnerWorkspaceTreeContract : ActivityResultContract<Uri?, WorkspaceTreeSelection?>() {
    override fun createIntent(context: Context, input: Uri?): Intent =
        Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).apply {
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION or
                Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION or Intent.FLAG_GRANT_PREFIX_URI_PERMISSION)
            if (input != null) putExtra(DocumentsContract.EXTRA_INITIAL_URI, input)
        }
    override fun parseResult(resultCode: Int, intent: Intent?): WorkspaceTreeSelection? {
        if (resultCode != Activity.RESULT_OK) return null
        val uri = intent?.data ?: return null
        val requested = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        return WorkspaceTreeSelection(uri, intent.flags and requested)
    }
}

data class WorkspaceTreeEntry(
    val relativePath: String,
    val uri: Uri,
    val mimeType: String,
    val sizeBytes: Long?
)

data class WorkspaceGrantStatus(
    val configuredCount: Int,
    val recoveredCount: Int,
    val missingCount: Int,
    val rootConfigured: Boolean = false,
    val rootRecovered: Boolean = false,
    val rootWritable: Boolean = false
) {
    fun render(): String = "workspace_files=$configuredCount recovered=$recoveredCount missing=$missingCount " +
        "root_configured=$rootConfigured root_recovered=$rootRecovered root_writable=$rootWritable"
}

/**
 * Owner-selected, exact-document read grants.
 *
 * The URI allowlist is encrypted with the Android Keystore-backed Core key.
 * A persisted SAF permission alone is never treated as authorization: the URI
 * must also be present in this exact allowlist.
 */
class OwnerWorkspaceGrantManager(context: Context, ownerToken: String) {
    private val appContext = context.applicationContext
    private val resolver = appContext.contentResolver
    private val crypto = AndroidCoreCrypto(appContext)
    private val ownerScopeId = MessageDigest.getInstance("SHA-256")
        .digest(ownerToken.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it.toInt() and 0xff) }
    private val preferences = appContext.getSharedPreferences(PREFERENCES + "_" + ownerScopeId.take(24), Context.MODE_PRIVATE)

    init {
        require(ownerToken.toByteArray(Charsets.UTF_8).size >= 32) { "An authenticated Owner token is required for workspace grants." }
    }

    @Synchronized
    fun addExactReadGrant(uri: Uri) {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "grant_exact_document")
        require(uri.scheme == "content" && uri.toString().length <= 2048) {
            "Workspace grant must be a bounded content URI."
        }
        val rawUri = uri.toString()
        val grants = loadUris().toMutableSet()
        if (rawUri in grants && uri in exactGrantedUris()) return
        require(grants.size < MAX_GRANTS || rawUri in grants) {
            "The Owner workspace grant limit has been reached."
        }

        val previousGrants = grants.toSet()
        val wasPersisted = resolver.persistedUriPermissions.any {
            it.uri == uri && it.isReadPermission
        }
        // Persist the encrypted intent first. If Android terminates the process
        // between this commit and takePersistableUriPermission(), recovery sees
        // a configured-but-not-recovered URI (fail-closed), never an untracked
        // OS permission that the Owner cannot later revoke through this manager.
        grants += rawUri
        saveUris(grants)
        try {
            resolver.takePersistableUriPermission(uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION)
            check(resolver.persistedUriPermissions.any { it.uri == uri && it.isReadPermission }) {
                "Android did not persist the selected document permission."
            }
        } catch (failure: Exception) {
            // Restore the prior encrypted allowlist. Preserve any OS permission
            // that existed before this grant attempt.
            runCatching { saveUris(previousGrants) }
            if (!wasPersisted) {
                runCatching {
                    resolver.releasePersistableUriPermission(
                        uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION
                    )
                }
            }
            throw failure
        }
    }

    @Synchronized
    fun setRepositoryRootGrant(uri: Uri, grantedFlags: Int) {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "grant_repository_root")
        require(uri.scheme == "content" && uri.toString().length <= 2048 && DocumentsContract.isTreeUri(uri)) {
            "Workspace root must be an Owner-selected SAF tree URI."
        }
        val readFlag = Intent.FLAG_GRANT_READ_URI_PERMISSION
        val writeFlag = Intent.FLAG_GRANT_WRITE_URI_PERMISSION
        val requestedFlags = grantedFlags and (readFlag or writeFlag)
        require(requestedFlags and readFlag != 0) {
            "Selected SAF provider did not grant read access to the workspace root."
        }
        val previous = loadRootUri()
        val previouslyPersistedFlags = resolver.persistedUriPermissions.firstOrNull { it.uri == uri }?.let {
            (if (it.isReadPermission) readFlag else 0) or (if (it.isWritePermission) writeFlag else 0)
        } ?: 0
        saveRootUri(uri.toString())
        try {
            resolver.takePersistableUriPermission(uri, requestedFlags)
            check(resolver.persistedUriPermissions.any {
                it.uri == uri && it.isReadPermission &&
                    (requestedFlags and writeFlag == 0 || it.isWritePermission)
            }) { "Android did not persist the SAF permissions granted by the selected provider." }
            if (previous != null && previous != uri) {
                val oldPermission = resolver.persistedUriPermissions.firstOrNull { it.uri == previous }
                val oldFlags = (if (oldPermission?.isReadPermission == true) readFlag else 0) or
                    (if (oldPermission?.isWritePermission == true) writeFlag else 0)
                if (oldFlags != 0) runCatching { resolver.releasePersistableUriPermission(previous, oldFlags) }
            } else if (previous == uri && requestedFlags and writeFlag == 0 &&
                previouslyPersistedFlags and writeFlag != 0) {
                runCatching { resolver.releasePersistableUriPermission(uri, writeFlag) }
            }
        } catch (failure: Exception) {
            runCatching { saveRootUri(previous?.toString()) }
            val newlyTakenFlags = requestedFlags and previouslyPersistedFlags.inv()
            if (newlyTakenFlags != 0) runCatching {
                resolver.releasePersistableUriPermission(uri, newlyTakenFlags)
            }
            throw failure
        }
    }

    @Synchronized
    fun repositoryRootUri(): Uri? {
        val configured = loadRootUri() ?: return null
        val active = resolver.persistedUriPermissions.any {
            it.uri == configured && it.isReadPermission
        }
        return configured.takeIf { active }
    }

    @Synchronized
    fun recoverStatus(): WorkspaceGrantStatus {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "recover_grants")
        val configured = loadUris()
        val persisted = resolver.persistedUriPermissions
            .filter { it.isReadPermission }
            .mapTo(mutableSetOf()) { it.uri.toString() }
        val recovered = configured.intersect(persisted)
        val root = loadRootUri()
        val rootPermission = resolver.persistedUriPermissions.firstOrNull { it.uri == root }
        return WorkspaceGrantStatus(
            configured.size, recovered.size, configured.size - recovered.size,
            rootConfigured = root != null,
            rootRecovered = root != null && root.toString() in persisted,
            rootWritable = rootPermission?.let { it.isReadPermission && it.isWritePermission } == true
        )
    }

    @Synchronized
    fun exactGrantedUris(): Set<Uri> {
        val configured = loadUris()
        val persisted = resolver.persistedUriPermissions
            .filter { it.isReadPermission }
            .mapTo(mutableSetOf()) { it.uri.toString() }
        return configured.intersect(persisted).mapTo(mutableSetOf(), Uri::parse)
    }

    fun readExact(uri: Uri, maxBytes: Int = MAX_SOURCE_BYTES): ByteArray {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "read_exact_document")
        require(maxBytes in 1..MAX_SOURCE_BYTES)
        require(uri in exactGrantedUris()) { "The exact workspace document has no active Owner grant." }
        val output = ByteArrayOutputStream()
        resolver.openInputStream(uri)?.use { input ->
            val buffer = ByteArray(8192)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                require(output.size() + count <= maxBytes) { "Workspace document exceeds the read limit." }
                output.write(buffer, 0, count)
            }
        } ?: throw IllegalStateException("Workspace document could not be opened.")
        return output.toByteArray()
    }

    /**
     * Enumerates a bounded source-only view of the Owner-selected repository tree.
     * Document IDs are provider-owned opaque values; path names are validated and
     * never interpreted as filesystem paths.
     */
    @Synchronized
    fun listRepositoryFiles(maxFiles: Int = 128, maxDepth: Int = 8): List<WorkspaceTreeEntry> {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "read_repository_tree")
        require(maxFiles in 1..128 && maxDepth in 1..8)
        val tree = repositoryRootUri() ?: throw IllegalStateException("Owner repository root is not recovered.")
        val rootDocumentId = DocumentsContract.getTreeDocumentId(tree)
        val visited = mutableSetOf(rootDocumentId)
        val found = mutableListOf<WorkspaceTreeEntry>()

        fun walk(parentDocumentId: String, prefix: String, depth: Int) {
            require(depth <= maxDepth) { "Workspace tree depth exceeds its bound." }
            val childrenUri = DocumentsContract.buildChildDocumentsUriUsingTree(tree, parentDocumentId)
            resolver.query(
                childrenUri,
                arrayOf(
                    DocumentsContract.Document.COLUMN_DOCUMENT_ID,
                    DocumentsContract.Document.COLUMN_DISPLAY_NAME,
                    DocumentsContract.Document.COLUMN_MIME_TYPE,
                    DocumentsContract.Document.COLUMN_SIZE
                ),
                null, null, null
            )?.use { cursor ->
                while (cursor.moveToNext()) {
                    val documentId = cursor.getString(0) ?: continue
                    if (!visited.add(documentId)) continue
                    require(visited.size <= MAX_DIRECTORY_VISITS) { "Workspace directory inventory exceeds its bound." }
                    val name = cursor.getString(1) ?: continue
                    if (!safeSegment(name)) continue
                    val relative = if (prefix.isEmpty()) name else "$prefix/$name"
                    val mime = cursor.getString(2).orEmpty()
                    if (mime == DocumentsContract.Document.MIME_TYPE_DIR) {
                        if (depth < maxDepth) walk(documentId, relative, depth + 1)
                    } else if (allowedSourcePath(relative)) {
                        val size = if (cursor.isNull(3)) null else cursor.getLong(3)
                        if (size != null && size > MAX_SOURCE_BYTES) continue
                        require(found.size < maxFiles) { "Workspace source inventory exceeds its file bound." }
                        found += WorkspaceTreeEntry(
                            relativePath = relative,
                            uri = DocumentsContract.buildDocumentUriUsingTree(tree, documentId),
                            mimeType = mime,
                            sizeBytes = size
                        )
                    }
                }
            } ?: throw IllegalStateException("Workspace provider could not enumerate a directory.")
        }

        walk(rootDocumentId, "", 0)
        return found.sortedBy { it.relativePath }
    }

    @Synchronized
    fun readRepositoryFile(relativePath: String, maxBytes: Int = MAX_SOURCE_BYTES): ByteArray {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "read_repository_tree")
        require(maxBytes in 1..MAX_SOURCE_BYTES && allowedSourcePath(relativePath))
        val entry = listRepositoryFiles().firstOrNull { it.relativePath == relativePath }
            ?: throw SecurityException("Requested source path is not present in the Owner-selected workspace.")
        if (entry.sizeBytes != null) require(entry.sizeBytes <= maxBytes)
        val output = ByteArrayOutputStream()
        resolver.openInputStream(entry.uri)?.use { input ->
            val buffer = ByteArray(8192)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                require(output.size() + count <= maxBytes) { "Workspace document exceeds the read limit." }
                output.write(buffer, 0, count)
            }
        } ?: throw IllegalStateException("Workspace source document could not be opened.")
        return output.toByteArray()
    }

    private fun safeSegment(value: String): Boolean = WorkspaceSourcePathPolicy.safeSegment(value)

    private fun allowedSourcePath(path: String): Boolean = WorkspaceSourcePathPolicy.isAllowed(path)

    @Synchronized
    fun revokeExactReadGrant(uri: Uri) {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "revoke_grants")
        val configured = loadUris().toMutableSet()
        configured.remove(uri.toString())
        saveUris(configured)
        runCatching {
            resolver.releasePersistableUriPermission(uri, android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
    }

    @Synchronized
    fun revokeAll() {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "revoke_grants")
        val configured = loadUris()
        configured.forEach { raw ->
            runCatching {
                resolver.releasePersistableUriPermission(
                    Uri.parse(raw),
                    android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION
                )
            }
        }
        loadRootUri()?.let { root ->
            val permission = resolver.persistedUriPermissions.firstOrNull { it.uri == root }
            val flags = (if (permission?.isReadPermission == true) Intent.FLAG_GRANT_READ_URI_PERMISSION else 0) or
                (if (permission?.isWritePermission == true) Intent.FLAG_GRANT_WRITE_URI_PERMISSION else 0)
            if (flags != 0) runCatching { resolver.releasePersistableUriPermission(root, flags) }
        }
        saveRootUri(null)
        saveUris(emptySet())
    }

    private fun loadRootUri(): Uri? {
        val encrypted = preferences.getString(KEY_ENCRYPTED_ROOT_URI, null) ?: return null
        val raw = crypto.decrypt(encrypted, rootAad())
        require(raw.startsWith("content://") && raw.length <= 2048)
        val uri = Uri.parse(raw)
        require(DocumentsContract.isTreeUri(uri))
        return uri
    }

    private fun saveRootUri(raw: String?) {
        val editor = preferences.edit()
        if (raw == null) editor.remove(KEY_ENCRYPTED_ROOT_URI)
        else {
            require(raw.startsWith("content://") && raw.length <= 2048)
            editor.putString(KEY_ENCRYPTED_ROOT_URI, crypto.encrypt(raw, rootAad()))
        }
        check(editor.commit()) { "Encrypted workspace root state could not be saved." }
    }

    private fun aad() = AAD_PREFIX + ownerScopeId
    private fun rootAad() = ROOT_AAD_PREFIX + ownerScopeId

    private fun loadUris(): Set<String> {
        val encrypted = preferences.getString(KEY_ENCRYPTED_URIS, null) ?: return emptySet()
        val decoded = crypto.decrypt(encrypted, aad())
        val json = JSONArray(decoded)
        return buildSet {
            for (index in 0 until json.length()) {
                val raw = json.getString(index)
                require(raw.startsWith("content://") && raw.length <= 2048)
                add(raw)
            }
        }
    }

    private fun saveUris(uris: Set<String>) {
        require(uris.size <= MAX_GRANTS)
        val encrypted = crypto.encrypt(JSONArray(uris.sorted()).toString(), aad())
        check(preferences.edit().putString(KEY_ENCRYPTED_URIS, encrypted).commit()) {
            "Encrypted workspace grant state could not be saved."
        }
    }

    companion object {
        private const val PREFERENCES = "dw_owner_workspace_grants"
        private const val KEY_ENCRYPTED_URIS = "exact_read_grants_enc"
        private const val KEY_ENCRYPTED_ROOT_URI = "repository_root_uri_enc"
        private const val AAD_PREFIX = "dw_owner_workspace:exact_read_grants:v1:"
        private const val ROOT_AAD_PREFIX = "dw_owner_workspace:repository_root:v1:"
        private const val MAX_GRANTS = 128
        private const val MAX_DIRECTORY_VISITS = 512
        private const val MAX_SOURCE_BYTES = 512 * 1024
    }
}

/** Exact, bounded source path policy shared by SAF inventory and tests. */
object WorkspaceSourcePathPolicy {
    private val allowedRoots = listOf(
        "src/", "app/", "lib/", "scripts/", "tests/",
        "android/app/src/main/java/", "android/app/src/test/java/"
    )
    private val blockedParts = setOf(
        "auth", "authentication", "authorization", "security", "permissions", "identity",
        "session", "crypto", "cryptography", "secret", "secrets", "credential", "credentials",
        "private_keys", ".ssh", "billing", "payment", "deploy", "deployment", "production",
        "ci", "workflow", "workflows", "actions", "signing", "keystore", "release",
        "node_modules", "build", "dist", "generated", "res", "assets", ".gradle"
    )
    private val extensions = setOf(
        "kt", "java", "py", "js", "mjs", "ts", "tsx", "sql", "xml", "md", "txt", "yml", "yaml", "json"
    )

    fun safeSegment(value: String): Boolean =
        value.isNotBlank() && value.length <= 120 && value !in setOf(".", "..") &&
            !value.startsWith(".") && '/' !in value && '\\' !in value && value.none { it.isISOControl() }

    fun isAllowed(path: String): Boolean {
        if (path.isBlank() || path.length > 240 || path.startsWith("/") || '\\' in path) return false
        val parts = path.split('/')
        if (parts.any { !safeSegment(it) } || allowedRoots.none(path::startsWith)) return false
        if (parts.any { it.lowercase() in blockedParts }) return false
        val name = parts.last().lowercase()
        if (name.startsWith(".env") ||
            listOf("token", "password", "secret", "private_key").any { it in name }) return false
        return name.substringAfterLast('.', "") in extensions
    }
}

/** Prefix-like or parent-folder matches are not valid; only an exact URI is granted. */
object WorkspaceGrantPolicy {
    fun isExactGrant(requestedUri: String, grants: Set<String>): Boolean =
        requestedUri.startsWith("content://") && requestedUri in grants
}
