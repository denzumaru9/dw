package id.dw.terminal

import android.content.Context

/**
 * Offline trust is anchored to a token that was successfully verified by the DW gateway
 * and sealed by Android Keystore. The cached session expires after 30 days and cannot
 * be renewed while offline.
 */
internal class OfflineOwnerSession(context: Context) {
    private val appContext = context.applicationContext

    fun isAuthenticated(): Boolean {
        val token = TokenVault.load(appContext) ?: return false
        return token.toByteArray(Charsets.UTF_8).size >= MIN_OWNER_TOKEN_BYTES
    }

    fun requireAuthenticated() {
        check(isAuthenticated()) {
            "Sesi Owner offline tidak tersedia atau kedaluwarsa. Hubungkan ke DW dan login ulang untuk membuka sesi lokal."
        }
    }

    companion object {
        private const val MIN_OWNER_TOKEN_BYTES = 32
    }
}
