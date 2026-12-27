package id.dw.terminal

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener

private val MatrixGreen = Color(0xFF00FF41)
private val MatrixDarkGreen = Color(0xFF003B12)
private val MatrixBlack = Color(0xFF000000)

class MainActivity : ComponentActivity() {
    override fun onStart() {
        super.onStart()
        TerminalInboxSyncWorker.cancel(this)
    }

    override fun onStop() {
        val token = TokenVault.load(this)
        if (token != null && token.toByteArray(Charsets.UTF_8).size >= 32) {
            TerminalInboxSyncWorker.enqueue(this)
        } else {
            TerminalInboxSyncWorker.cancel(this)
        }
        super.onStop()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(
                colorScheme = darkColorScheme(
                    primary = MatrixGreen,
                    onPrimary = MatrixBlack,
                    secondary = MatrixGreen,
                    onSecondary = MatrixBlack,
                    background = MatrixBlack,
                    onBackground = MatrixGreen,
                    surface = Color(0xFF050805),
                    onSurface = MatrixGreen,
                    surfaceVariant = Color(0xFF0B1A0E),
                    onSurfaceVariant = Color(0xFFB5F5C2),
                    secondaryContainer = MatrixDarkGreen,
                    onSecondaryContainer = MatrixGreen,
                    outline = MatrixDarkGreen
                )
            ) {
                Surface(modifier = Modifier.fillMaxSize(), color = MatrixBlack) {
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
    val notificationPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { }
    var serverUrl by rememberSaveable { mutableStateOf(DW_TERMINAL_ORIGIN) }
    val savedOwnerToken = remember(context) { TokenVault.load(context) }
    var ownerToken by remember { mutableStateOf(savedOwnerToken.orEmpty()) }
    var checkingSavedSession by remember { mutableStateOf(!savedOwnerToken.isNullOrBlank()) }
    var authenticated by rememberSaveable { mutableStateOf(false) }
    var draft by rememberSaveable { mutableStateOf("") }
    var status by rememberSaveable { mutableStateOf("Belum terhubung") }
    var deviceReport by remember { mutableStateOf<String?>(null) }
    var cursor by remember { mutableStateOf(0L) }
    val messages = remember { mutableStateListOf<TerminalMessage>() }
    val messageListState = rememberLazyListState()
    val outbox = remember(context) { TerminalOutbox(context) }
    var flushingOutbox by remember { mutableStateOf(false) }
    var pendingOutboxCount by remember { mutableStateOf(0) }
    var updateStatus by rememberSaveable { mutableStateOf("Pembaruan aplikasi diperiksa secara manual.") }
    var updateBusy by remember { mutableStateOf(false) }
    var downloadedUpdate by remember { mutableStateOf<DownloadedUpdate?>(null) }

    LaunchedEffect(outbox) {
        try {
            pendingOutboxCount = withContext(Dispatchers.IO) { outbox.pending().size }
        } catch (_: Exception) {
            status = "Antrean offline terenkripsi perlu pemeriksaan penyimpanan."
        }
    }

    LaunchedEffect(messages.lastOrNull()?.id) {
        if (messages.isNotEmpty()) messageListState.animateScrollToItem(messages.lastIndex)
    }

    fun mergeMessages(fresh: List<TerminalMessage>) {
        fresh.forEach { item ->
            if (messages.none { it.id == item.id }) {
                messages.add(item)
                if (messages.size > 500) messages.removeAt(0)
            }
            if (item.id > cursor) cursor = item.id
        }
    }

    suspend fun fetchLatestInbox(token: String = ownerToken): List<TerminalMessage> = withContext(Dispatchers.IO) {
        val latest = TerminalApi(serverUrl, token).inboxLatest()
        if (latest.isNotEmpty()) {
            check(TerminalInboxCursor(context).advance(latest.maxOf { it.id })) {
                "Riwayat inbox gagal disimpan untuk pemulihan latar belakang."
            }
        }
        latest
    }

    suspend fun fetchInbox(after: Long): List<TerminalMessage> = withContext(Dispatchers.IO) {
        val fresh = TerminalApi(serverUrl, ownerToken).inbox(after)
        if (fresh.isNotEmpty()) {
            check(TerminalInboxCursor(context).advance(fresh.maxOf { it.id })) {
                "Riwayat inbox gagal disimpan untuk pemulihan latar belakang."
            }
        }
        fresh
    }

    fun checkForUpdates() {
        if (updateBusy) return
        updateBusy = true
        updateStatus = "Memeriksa rilis resmi DW…"
        scope.launch {
            try {
                when (val result = withContext(Dispatchers.IO) {
                    UpdateManager(context).checkAndDownload()
                }) {
                    UpdateCheckResult.NoRelease -> {
                        downloadedUpdate = null
                        updateStatus = "Belum ada rilis Android resmi DW."
                    }
                    UpdateCheckResult.UpToDate -> {
                        downloadedUpdate = null
                        updateStatus = "Aplikasi sudah menggunakan versi terbaru."
                    }
                    is UpdateCheckResult.Downloaded -> {
                        downloadedUpdate = result.update
                        updateStatus = "Versi ${result.update.versionName} sudah diunduh dan SHA-256 terverifikasi."
                    }
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                downloadedUpdate = null
                updateStatus = error.message?.take(180) ?: "Pemeriksaan pembaruan gagal."
            } finally {
                updateBusy = false
            }
        }
    }

    fun installDownloadedUpdate() {
        val update = downloadedUpdate ?: return
        try {
            val manager = UpdateManager(context)
            if (!manager.canInstallPackages()) {
                updateStatus = "Izinkan DW memasang pembaruan dari sumber ini, lalu tekan Pasang pembaruan lagi."
                context.startActivity(manager.unknownSourcesSettingsIntent())
                return
            }
            context.startActivity(manager.installIntent(update))
        } catch (error: Exception) {
            updateStatus = error.message?.take(180) ?: "Pemasangan pembaruan tidak dapat dimulai."
        }
    }

    suspend fun flushOutbox() {
        if (!authenticated || flushingOutbox || serverUrl.isBlank() || ownerToken.length < 32) return
        flushingOutbox = true
        try {
            val pending = withContext(Dispatchers.IO) { outbox.pending() }
            pendingOutboxCount = pending.size
            var deliveryFailed = false
            for ((index, item) in pending.withIndex()) {
                try {
                    val accepted = withContext(Dispatchers.IO) {
                        TerminalApi(serverUrl, ownerToken).send(item.text, item.id)
                    }
                    withContext(Dispatchers.IO) { outbox.remove(item.id) }
                    pendingOutboxCount = pending.size - index - 1
                    mergeMessages(listOf(accepted))
                } catch (_: Exception) {
                    deliveryFailed = true
                    val remaining = withContext(Dispatchers.IO) { outbox.pending().size }
                    status = "Antrean offline · ${remaining} pesan menunggu pengiriman"
                    break
                }
            }
            if (!deliveryFailed && pending.isNotEmpty()) {
                status = "Pesan terkirim · antrean offline kosong"
            }
        } finally {
            flushingOutbox = false
        }
    }

    LaunchedEffect(authenticated) {
        if (
            authenticated && Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(
                context, Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    LaunchedEffect(savedOwnerToken) {
        val saved = savedOwnerToken?.takeIf { it.toByteArray(Charsets.UTF_8).size >= 32 }
        if (saved != null) {
            try {
                val baselineMillis = System.currentTimeMillis()
                val inbox = fetchLatestInbox(saved)
                check(TerminalInboxCursor(context).initializeBaseline(
                    inbox.maxOfOrNull { it.id } ?: 0L,
                    baselineMillis
                )) { "Baseline notifikasi gagal disimpan." }
                mergeMessages(inbox)
                authenticated = true
                OutboxFlushWorker.enqueue(context)
                status = "Terhubung · ${inbox.size} pesan"
            } catch (error: Exception) {
                Toast.makeText(
                    context,
                    "DW belum dapat dihubungi. Token tetap tersimpan; tekan tombol koneksi untuk mencoba lagi.",
                    Toast.LENGTH_LONG
                ).show()
            }
        }
        checkingSavedSession = false
    }

    fun refreshInbox() {
        if (!authenticated || serverUrl.isBlank() || ownerToken.length < 32) return
        scope.launch {
            try {
                val fresh = fetchInbox(cursor)
                mergeMessages(fresh)
            } catch (_: Exception) {
                // HTTP polling remains the recovery path.
            }
        }
    }

    LaunchedEffect(serverUrl, ownerToken, authenticated) {
        if (!authenticated || serverUrl.isBlank() || ownerToken.length < 32) return@LaunchedEffect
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

    LaunchedEffect(serverUrl, ownerToken, authenticated) {
        if (!authenticated || serverUrl.isBlank() || ownerToken.length < 32) return@LaunchedEffect
        while (isActive) {
            try {
                flushOutbox()
                val fresh = fetchInbox(cursor)
                mergeMessages(fresh)
                if (!status.startsWith("Real-time aktif") && !status.startsWith("Antrean offline")) {
                    status = "Terhubung · " + messages.size + " pesan"
                }
            } catch (error: Exception) {
                status = error.message ?: "Koneksi DW belum tersedia"
            }
            delay(5000)
        }
    }

    if (!authenticated) {
        Box(
            modifier = Modifier.fillMaxSize().padding(horizontal = 32.dp),
            contentAlignment = Alignment.Center
        ) {
            Column(
                modifier = Modifier.fillMaxWidth().verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center
            ) {
                Text(
                    text = "DW",
                    color = MatrixGreen,
                    fontFamily = FontFamily.Monospace,
                    fontWeight = FontWeight.Black,
                    fontSize = 68.sp,
                    letterSpacing = 12.sp,
                    textAlign = TextAlign.Center
                )
                Spacer(Modifier.height(16.dp))
                Button(
                    onClick = { context.startActivity(Intent(context, DeviceAccessActivity::class.java)) },
                    colors = ButtonDefaults.buttonColors(containerColor = MatrixDarkGreen, contentColor = MatrixGreen)
                ) { Text("Izin Perangkat & Aplikasi") }
                Button(
                    onClick = { context.startActivity(Intent(context, OfflineCoreActivity::class.java)) },
                    colors = ButtonDefaults.buttonColors(containerColor = MatrixDarkGreen, contentColor = MatrixGreen)
                ) { Text("Buka DW Core Lokal") }
                Button(
                    enabled = !updateBusy,
                    onClick = { checkForUpdates() },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MatrixDarkGreen,
                        contentColor = MatrixGreen
                    )
                ) { Text(if (updateBusy) "Memeriksa…" else "Periksa pembaruan") }
                downloadedUpdate?.let {
                    Button(
                        onClick = { installDownloadedUpdate() },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MatrixGreen,
                            contentColor = MatrixBlack
                        )
                    ) { Text("Pasang pembaruan ${it.versionName}") }
                }
                Text(updateStatus, style = MaterialTheme.typography.bodySmall, color = MatrixGreen)
                Spacer(Modifier.height(22.dp))
                OutlinedTextField(
                    value = ownerToken,
                    onValueChange = { ownerToken = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("Owner Token") },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                    shape = RoundedCornerShape(8.dp)
                )
                Spacer(Modifier.height(22.dp))
                Button(
                    enabled = !checkingSavedSession && serverUrl.startsWith("https://") &&
                        ownerToken.toByteArray(Charsets.UTF_8).size >= 32,
                    onClick = {
                        scope.launch {
                            try {
                                val baselineMillis = System.currentTimeMillis()
                                val inbox = fetchLatestInbox()
                                check(TerminalInboxCursor(context).initializeBaseline(
                                    inbox.maxOfOrNull { it.id } ?: 0L,
                                    baselineMillis
                                )) { "Baseline notifikasi gagal disimpan." }
                                TokenVault.save(context, ownerToken)
                                mergeMessages(inbox)
                                authenticated = true
                                OutboxFlushWorker.enqueue(context)
                                status = "Login berhasil · ${inbox.size} pesan dimuat"
                            } catch (error: Exception) {
                                Toast.makeText(
                                    context,
                                    error.message ?: "Login gagal",
                                    Toast.LENGTH_SHORT
                                ).show()
                            }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MatrixGreen,
                        contentColor = MatrixBlack,
                        disabledContainerColor = MatrixDarkGreen,
                        disabledContentColor = MatrixGreen
                    ),
                    shape = RoundedCornerShape(8.dp)
                ) {
                    Text("Masuk", fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.height(24.dp))
            }
        }
    } else {
        Column(
            modifier = Modifier.fillMaxSize().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    "DW",
                    color = MatrixGreen,
                    fontFamily = FontFamily.Monospace,
                    fontWeight = FontWeight.Black,
                    fontSize = 28.sp,
                    letterSpacing = 4.sp
                )
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Button(
                        onClick = { context.startActivity(Intent(context, OfflineCoreActivity::class.java)) },
                        colors = ButtonDefaults.buttonColors(containerColor = MatrixDarkGreen, contentColor = MatrixGreen)
                    ) { Text("Core Lokal") }
                    Button(
                        onClick = {
                            deviceReport = try {
                                DeviceCapabilities.capture(context).toDisplayText()
                            } catch (_: Exception) {
                                "Informasi kemampuan perangkat tidak dapat dibaca."
                            }
                        },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MatrixDarkGreen,
                            contentColor = MatrixGreen
                        )
                    ) { Text("Perangkat") }
                    Button(
                        onClick = {
                            TerminalInboxSyncWorker.cancel(context)
                            OutboxFlushWorker.cancel(context)
                            TokenVault.clear(context)
                            ownerToken = ""
                            authenticated = false
                            messages.clear()
                            cursor = 0L
                            status = "Akses dihapus dari perangkat"
                        },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MatrixDarkGreen,
                            contentColor = MatrixGreen
                        )
                    ) { Text("Keluar") }
                }
            }
            Text(status, style = MaterialTheme.typography.bodySmall, color = MatrixGreen)
            Text("Antrean offline: $pendingOutboxCount", style = MaterialTheme.typography.labelSmall, color = MatrixGreen)
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Button(
                    enabled = !updateBusy,
                    onClick = { checkForUpdates() },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MatrixDarkGreen,
                        contentColor = MatrixGreen
                    )
                ) { Text(if (updateBusy) "Memeriksa…" else "Periksa pembaruan") }
                downloadedUpdate?.let {
                    Button(
                        onClick = { installDownloadedUpdate() },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = MatrixGreen,
                            contentColor = MatrixBlack
                        )
                    ) { Text("Pasang ${it.versionName}") }
                }
            }
            Text(updateStatus, style = MaterialTheme.typography.labelSmall, color = MatrixGreen)
            LazyColumn(
                state = messageListState,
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
                                style = MaterialTheme.typography.labelMedium,
                                color = MatrixGreen
                            )
                            Text(item.text, color = MatrixGreen)
                            Text(
                                item.createdAt,
                                style = MaterialTheme.typography.labelSmall,
                                color = MatrixGreen.copy(alpha = 0.7f)
                            )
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
                            withContext(Dispatchers.IO) { outbox.enqueue(textToSend) }
                            pendingOutboxCount = withContext(Dispatchers.IO) { outbox.pending().size }
                            OutboxFlushWorker.enqueue(context)
                            status = "Pesan disimpan di antrean · mengirim ke DW…"
                            flushOutbox()
                        } catch (error: Exception) {
                            draft = textToSend
                            status = error.message ?: "Pesan gagal disimpan"
                        }
                    }
                },
                colors = ButtonDefaults.buttonColors(
                    containerColor = MatrixGreen,
                    contentColor = MatrixBlack
                )
            ) { Text("Kirim ke DW") }
        }
    }

    deviceReport?.let { report ->
        AlertDialog(
            onDismissRequest = { deviceReport = null },
            title = { Text("Kemampuan Perangkat") },
            text = { SelectionContainer { Text(report) } },
            confirmButton = {
                Button(onClick = { deviceReport = null }) { Text("Tutup") }
            },
            containerColor = Color(0xFF050805),
            titleContentColor = MatrixGreen,
            textContentColor = MatrixGreen
        )
    }
}
