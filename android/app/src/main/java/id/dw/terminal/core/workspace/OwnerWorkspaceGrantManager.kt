package id.dw.terminal.core.workspace

import android.content.Context
import android.net.Uri
import id.dw.terminal.core.crypto.AndroidCoreCrypto
import id.dw.terminal.core.policy.PhoneCoreGovernance
import org.json.JSONArray
import java.io.ByteArrayOutputStream
import java.security.MessageDigest

data class WorkspaceGrantStatus(
    val configuredCount: Int,
    val recoveredCount: Int,
    val missingCount: Int
) {
    fun render(): String = "workspace_files=$configuredCount recovered=$recoveredCount missing=$missingCount"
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
    fun recoverStatus(): WorkspaceGrantStatus {
        PhoneCoreGovernance.requireAllowed("workspace.owner", "recover_grants")
        val configured = loadUris()
        val persisted = resolver.persistedUriPermissions
            .filter { it.isReadPermission }
            .mapTo(mutableSetOf()) { it.uri.toString() }
        val recovered = configured.intersect(persisted)
        return WorkspaceGrantStatus(configured.size, recovered.size, configured.size - recovered.size)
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
        saveUris(emptySet())
    }

    private fun aad() = AAD_PREFIX + ownerScopeId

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
        private const val AAD_PREFIX = "dw_owner_workspace:exact_read_grants:v1:"
        private const val MAX_GRANTS = 128
        private const val MAX_SOURCE_BYTES = 512 * 1024
    }
}

/** Prefix-like or parent-folder matches are not valid; only an exact URI is granted. */
object WorkspaceGrantPolicy {
    fun isExactGrant(requestedUri: String, grants: Set<String>): Boolean =
        requestedUri.startsWith("content://") && requestedUri in grants
}
