package id.dw.terminal

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    TerminalScreen()
                }
            }
        }
    }
}

@androidx.compose.runtime.Composable
private fun TerminalScreen() {
    val context = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    var serverUrl by rememberSaveable { mutableStateOf("https://dw-memory-worker.denzumaru.workers.dev") }
    var ownerToken by remember { mutableStateOf(TokenVault.load(context).orEmpty()) }
    var draft by rememberSaveable { mutableStateOf("") }
    var status by rememberSaveable { mutableStateOf("URL DW sudah diisi. Token owner perlu enrollment; bukan token GitHub.") }
    var cursor by remember { mutableStateOf(0L) }
    val messages = remember { mutableStateListOf<TerminalMessage>() }

    fun mergeMessages(fresh: List<TerminalMessage>) {
        fresh.forEach { item ->
            if (messages.none { it.id == item.id }) {
                messages.add(item)
                if (messages.size > 500) messages.removeAt(0)
            }
            if (item.id > cursor) cursor = item.id
        }
    }

    fun refreshInbox() {
        if (serverUrl.isBlank() || ownerToken.length < 32) return
        scope.launch {
            try {
                val fresh = withContext(Dispatchers.IO) {
                    TerminalApi(serverUrl, ownerToken).inbox(cursor)
                }
                mergeMessages(fresh)
            } catch (_: Exception) {
                // The existing HTTP polling loop remains the recovery path.
            }
        }
    }

    LaunchedEffect(serverUrl, ownerToken) {
        if (serverUrl.isBlank() || ownerToken.length < 32) return@LaunchedEffect
        while (isActive) {
            val disconnected = CompletableDeferred<Unit>()
            val socket = TerminalApi(serverUrl, ownerToken).connect(object : WebSocketListener() {
                override fun onOpen(webSocket: WebSocket, response: Response) {
                    scope.launch {
                        status = "Real-time aktif · HTTP fallback tersedia"
                        refreshInbox()
                    }
                }

                override fun onMessage(webSocket: WebSocket, text: String) {
                    // WebSocket carries only a notification cursor, never message bodies.
                    refreshInbox()
                }

                override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                    scope.launch { status = "Real-time terputus · mencoba menyambung ulang" }
                    disconnected.complete(Unit)
                }

                override fun onFailure(webSocket: WebSocket, error: Throwable, response: Response?) {
                    scope.launch { status = "Real-time tidak tersedia · HTTP fallback aktif" }
                    disconnected.complete(Unit)
                }
            })
            try {
                disconnected.await()
            } finally {
                socket.cancel()
            }
            if (isActive) delay(3000)
        }
    }

    LaunchedEffect(serverUrl, ownerToken) {
        if (serverUrl.isBlank() || ownerToken.length < 32) return@LaunchedEffect
        while (true) {
            try {
                val fresh = withContext(Dispatchers.IO) {
                    TerminalApi(serverUrl, ownerToken).inbox(cursor)
                }
                mergeMessages(fresh)
                if (!status.startsWith("Real-time aktif")) {
                    status = "Terhubung · " + messages.size + " pesan"
                }
            } catch (error: Exception) {
                status = error.message ?: "Koneksi DW belum tersedia"
            }
            delay(5000)
        }
    }

    Column(
        modifier = Modifier.fillMaxSize().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("DW TERMINAL", style = MaterialTheme.typography.headlineSmall)
        Text("Komunikasi aman dengan Deterministic Worker")
        OutlinedTextField(
            value = serverUrl,
            onValueChange = { serverUrl = it },
            modifier = Modifier.fillMaxWidth(),
            label = { Text("URL HTTPS DW Terminal") },
            supportingText = { Text("URL Worker DW sudah diisi otomatis. Jangan ubah kecuali endpoint berganti.") },
            singleLine = true
        )
        OutlinedTextField(
            value = ownerToken,
            onValueChange = { ownerToken = it },
            modifier = Modifier.fillMaxWidth(),
            label = { Text("Owner enrollment token") },
            supportingText = { Text("Token owner DW, bukan GitHub Personal Access Token. Disimpan terenkripsi di Android Keystore.") },
            visualTransformation = PasswordVisualTransformation(),
            singleLine = true
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                enabled = serverUrl.startsWith("https://") && ownerToken.toByteArray(Charsets.UTF_8).size >= 32,
                onClick = {
                    status = "Memeriksa akses ke DW…"
                    scope.launch {
                        try {
                            val inbox = withContext(Dispatchers.IO) {
                                TerminalApi(serverUrl, ownerToken).inbox(0)
                            }
                            TokenVault.save(context, ownerToken)
                            mergeMessages(inbox)
                            status = "Login berhasil · token tersimpan aman · ${inbox.size} pesan dimuat"
                        } catch (error: Exception) {
                            status = error.message ?: "Login gagal. Periksa URL dan owner token."
                        }
                    }
                }
            ) { Text("Hubungkan & simpan") }
            Button(onClick = {
                TokenVault.clear(context)
                ownerToken = ""
                status = "Akses dihapus dari perangkat"
            }) { Text("Putus akses") }
        }
        Text(status, style = MaterialTheme.typography.bodySmall)
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(messages, key = { it.id }) { item ->
                Surface(
                    color = if (item.direction == "dw_to_owner")
                        MaterialTheme.colorScheme.secondaryContainer
                    else MaterialTheme.colorScheme.surfaceVariant,
                    shape = MaterialTheme.shapes.medium
                ) {
                    Column(Modifier.fillMaxWidth().padding(12.dp)) {
                        Text(
                            if (item.direction == "dw_to_owner") "DW" else "Saya",
                            style = MaterialTheme.typography.labelMedium
                        )
                        Text(item.text)
                        Text(item.createdAt, style = MaterialTheme.typography.labelSmall)
                    }
                }
            }
        }
        OutlinedTextField(
            value = draft,
            onValueChange = { draft = it.take(4000) },
            modifier = Modifier.fillMaxWidth(),
            label = { Text("Pesan untuk DW") },
            minLines = 2
        )
        Button(
            enabled = serverUrl.isNotBlank() && ownerToken.length >= 32 && draft.isNotBlank(),
            modifier = Modifier.fillMaxWidth(),
            onClick = {
                val textToSend = draft
                draft = ""
                status = "Mengirim pesan…"
                scope.launch {
                    try {
                        withContext(Dispatchers.IO) {
                            TerminalApi(serverUrl, ownerToken).send(textToSend)
                        }
                        status = "Pesan terkirim ke DW"
                    } catch (error: Exception) {
                        draft = textToSend
                        status = error.message ?: "Pesan gagal dikirim"
                    }
                }
            }
        ) { Text("Kirim ke DW") }
    }
}
