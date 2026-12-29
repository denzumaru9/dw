package id.dw.terminal

import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.safeDrawingPadding
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp

/** Explicit Sharesheet entry point. Binary data is described, never uploaded or analyzed. */
class ShareReceiverActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val previewState = mutableStateOf(SharePreviewState("", "Memeriksa metadata berbagi…", true))
        setContent {
            DwTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val parsed = previewState.value
                    SharePreview(
                        text = parsed.text,
                        attachments = parsed.attachments,
                        isLoading = parsed.isLoading,
                        onOpenTerminal = {
                            val draft = buildString {
                                if (parsed.text.isNotBlank()) append(parsed.text.take(MAX_SHARED_TEXT))
                                if (parsed.attachments.isNotBlank()) {
                                    if (isNotEmpty()) append("\n\n")
                                    append("Lampiran yang dibagikan (metadata saja; file belum dibaca atau dianalisis):\n")
                                    append(parsed.attachments)
                                }
                            }.take(MAX_SHARED_TEXT)
                            startActivity(
                                Intent(this, MainActivity::class.java)
                                    .putExtra(Intent.EXTRA_TEXT, draft)
                                    .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                            )
                            finish()
                        },
                        onCancel = { finish() }
                    )
                }
            }
        }
        lifecycleScope.launch {
            val parsed = runCatching {
                withContext(Dispatchers.IO) { parseShareIntent(intent) }
            }.getOrElse {
                // A hostile, revoked, or broken content-provider URI must not leave
                // the Share UI permanently loading or crash the receiving Activity.
                "" to "Metadata lampiran tidak dapat dibaca. Anda tetap dapat membatalkan berbagi."
            }
            previewState.value = SharePreviewState(parsed.first, parsed.second, false)
        }
    }

    private fun parseShareIntent(source: Intent): Pair<String, String> {
        if (source.action != Intent.ACTION_SEND && source.action != Intent.ACTION_SEND_MULTIPLE) {
            return "" to "Jenis berbagi tidak didukung."
        }
        val text = source.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()
            ?.take(MAX_SHARED_TEXT).orEmpty()
        val uris = linkedSetOf<Uri>()
        source.clipData?.let { clip ->
            for (position in 0 until minOf(clip.itemCount, MAX_ATTACHMENTS)) {
                clip.getItemAt(position).uri?.let(uris::add)
            }
        }
        runCatching { sharedUri(source)?.let(uris::add) }
        runCatching {
            sharedUris(source)?.take(MAX_ATTACHMENTS)?.forEach(uris::add)
        }
        val descriptions = uris.take(MAX_ATTACHMENTS).mapIndexed { position, uri ->
            val name = displayName(uri) ?: "Lampiran ${position + 1}"
            val mime = runCatching { contentResolver.getType(uri) }.getOrNull()
                ?: source.type ?: "tipe tidak diketahui"
            "${position + 1}. ${name.take(100)} · ${mime.take(100)}"
        }
        val summary = if (descriptions.isEmpty()) {
            if (text.isBlank()) "Tidak ada teks atau lampiran yang dapat dibaca." else ""
        } else descriptions.joinToString("\n")
        return text to summary
    }

    @Suppress("DEPRECATION")
    private fun sharedUri(source: Intent): Uri? =
        if (Build.VERSION.SDK_INT >= 33) {
            source.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        } else {
            source.getParcelableExtra(Intent.EXTRA_STREAM)
        }

    @Suppress("DEPRECATION")
    private fun sharedUris(source: Intent): ArrayList<Uri>? =
        if (Build.VERSION.SDK_INT >= 33) {
            source.getParcelableArrayListExtra(Intent.EXTRA_STREAM, Uri::class.java)
        } else {
            source.getParcelableArrayListExtra(Intent.EXTRA_STREAM)
        }

    /** Content-provider metadata may block; caller always invokes this on Dispatchers.IO. */
    private fun displayName(uri: Uri): String? {
        if (uri.scheme != "content") return null
        return try {
            contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                ?.use { result ->
                    if (result.moveToFirst()) {
                        val index = result.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                        if (index >= 0) result.getString(index) else null
                    } else null
                }
        } catch (_: Exception) {
            null
        }
    }

    companion object {
        private const val MAX_ATTACHMENTS = 10
        private const val MAX_SHARED_TEXT = 4000
    }
}

private data class SharePreviewState(val text: String, val attachments: String, val isLoading: Boolean)

@Composable
private fun SharePreview(
    text: String,
    attachments: String,
    isLoading: Boolean,
    onOpenTerminal: () -> Unit,
    onCancel: () -> Unit
) {
    Column(
        modifier = Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Text("Dibagikan ke DW", style = MaterialTheme.typography.headlineSmall)
        Text("Konten hanya diteruskan ke composer Terminal setelah Anda memilih Buka DW Terminal. Tidak ada unggahan otomatis.")
        if (text.isNotBlank()) {
            Text("Teks:", style = MaterialTheme.typography.titleMedium)
            Text(text.take(1200))
        }
        if (attachments.isNotBlank()) {
            Text("Lampiran:", style = MaterialTheme.typography.titleMedium)
            Text(attachments)
            Text("File biner belum diimpor atau dianalisis oleh model lokal.")
        }
        Button(onClick = onOpenTerminal, enabled = !isLoading, modifier = Modifier.fillMaxWidth()) { Text(if (isLoading) "Memeriksa lampiran…" else "Buka DW Terminal") }
        Button(onClick = onCancel, modifier = Modifier.fillMaxWidth()) { Text("Batal") }
    }
}
