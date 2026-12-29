package id.dw.terminal

import androidx.compose.material3.TextButton
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.DropdownMenu
import androidx.compose.foundation.layout.safeDrawingPadding
import android.Manifest
import android.app.Activity
import android.content.ComponentName
import android.content.ClipboardManager
import android.content.ClipData
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Bundle
import android.os.Build
import android.speech.SpeechRecognizer
import android.os.IBinder
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.background
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.IconButton
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.DisposableEffect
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
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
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
import id.dw.terminal.core.CoreReply
import id.dw.terminal.core.workspace.OwnerWorkspaceGrantManager
import id.dw.terminal.core.workspace.OwnerWorkspaceTreeContract
import id.dw.terminal.core.media.OfflineSpeechCapture

private val MatrixGreen = Color(0xFF00FF41)
private val MatrixDarkGreen = Color(0xFF003B12)
private val MatrixBlack = Color(0xFF000000)

class MainActivity : ComponentActivity() {
    private var coreBound = false
    private val foregroundState = mutableStateOf(false)
    private val coreServiceState = mutableStateOf<DwCoreService?>(null)
    private val sharedTextState = mutableStateOf<String?>(null)
    private val coreConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, service: IBinder?) {
            coreServiceState.value = (service as? DwCoreService.LocalBinder)?.service()
        }
        override fun onServiceDisconnected(name: ComponentName?) { coreServiceState.value = null }
        override fun onBindingDied(name: ComponentName?) { coreServiceState.value = null }
        override fun onNullBinding(name: ComponentName?) { coreServiceState.value = null }
    }

    override fun onStart() {
        super.onStart()
        foregroundState.value = true
        TerminalInboxSyncWorker.cancel(this)
        OutboxFlushWorker.cancel(this)
        if (!coreBound) {
            coreBound = bindService(
                Intent(this, DwCoreService::class.java),
                coreConnection,
                Context.BIND_AUTO_CREATE
            )
        }
    }

    override fun onStop() {
        foregroundState.value = false
        // Keep the bound Core host alive while this Activity is stopped but not
        // destroyed. Core tasks may finish in the service; foreground network
        // polling is cancelled and WorkManager owns background inbox sync.
        val token = TokenVault.load(this)
        if (token != null && token.toByteArray(Charsets.UTF_8).size >= 32) {
            TerminalInboxSyncWorker.enqueue(this)
            OutboxFlushWorker.enqueue(this)
        } else {
            TerminalInboxSyncWorker.cancel(this)
            OutboxFlushWorker.cancel(this)
        }
        super.onStop()
    }

    override fun onDestroy() {
        foregroundState.value = false
        if (coreBound) {
            runCatching { unbindService(coreConnection) }
            coreBound = false
            coreServiceState.value = null
        }
        super.onDestroy()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        sharedTextState.value = intent.getStringExtra(Intent.EXTRA_TEXT)
        setContent {
            DwTheme {
                Surface(modifier = Modifier.fillMaxSize(), color = MatrixBlack) {
                    TerminalScreen(
                        coreService = coreServiceState.value,
                        sharedText = sharedTextState.value,
                        isForeground = foregroundState.value,
                        onSharedTextConsumed = { sharedTextState.value = null }
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        sharedTextState.value = intent.getStringExtra(Intent.EXTRA_TEXT)
    }
}

@androidx.compose.runtime.Composable
private fun TerminalScreen(
    coreService: DwCoreService?,
    sharedText: String?,
    isForeground: Boolean,
    onSharedTextConsumed: () -> Unit
) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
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
    var coreBusy by remember { mutableStateOf(false) }
    var coreStatus by rememberSaveable { mutableStateOf("menyiapkan runtime lokal…") }
    var coreStreamingText by remember { mutableStateOf("") }
    var coreActivityLogOpen by remember { mutableStateOf(false) }
    var coreActivityLog by remember { mutableStateOf<List<String>>(emptyList()) }
    var backupDialogMode by remember { mutableStateOf<String?>(null) }
    var backupPassphrase by remember { mutableStateOf("") }
    var backupEnvelopeToRestore by remember { mutableStateOf<String?>(null) }
    var pendingBackupExport by remember { mutableStateOf<String?>(null) }
    var backupStatus by rememberSaveable { mutableStateOf("Backup terenkripsi disimpan lokal melalui penyimpanan perangkat.") }
    var quarantinePreview by remember { mutableStateOf<String?>(null) }
    var workspaceStatus by rememberSaveable { mutableStateOf("workspace_files=0 recovered=0 missing=0") }
    var workspacePreview by remember { mutableStateOf<String?>(null) }
    val workspaceGrantManager = remember(context, ownerToken) {
        ownerToken.takeIf { it.toByteArray(Charsets.UTF_8).size >= 32 }
            ?.let { OwnerWorkspaceGrantManager(context, it) }
    }
    val coreBugLog = remember { mutableStateListOf<String>() }
    var speechStatus by rememberSaveable { mutableStateOf("ASR offline belum dijalankan.") }
    var speechCapture by remember { mutableStateOf<OfflineSpeechCapture?>(null) }
    var startOfflineSpeech: () -> Unit = {}

    fun copyToClipboard(label: String, value: String) {
        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        clipboard.setPrimaryClip(ClipData.newPlainText(label, value))
        Toast.makeText(context, "$label disalin", Toast.LENGTH_SHORT).show()
    }

    fun recordBug(area: String, error: Throwable) {
        // Exception messages can contain request URLs, provider payloads, or other
        // private data. Persist only bounded identifiers, never the raw message.
        val safeArea = area.filter { it.isLetterOrDigit() || it in "-_." }.take(48).ifBlank { "client" }
        val safeType = error.javaClass.simpleName
            .filter { it.isLetterOrDigit() || it == '_' }
            .take(64)
            .ifBlank { "Exception" }
        val line = "BUG · ${System.currentTimeMillis()} · $safeArea · $safeType"
        coreBugLog.add(line)
        while (coreBugLog.size > 200) coreBugLog.removeAt(0)
        if (coreActivityLogOpen) coreActivityLog = (coreActivityLog + line).takeLast(300)
        if (authenticated) {
            scope.launch {
                withContext(Dispatchers.IO) {
                    runCatching {
                        coreService?.runtime?.recordClientBug(safeArea, safeType)
                    }
                }
            }
        }
    }

    val speechPermissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) startOfflineSpeech() else speechStatus = "Izin mikrofon ditolak; ASR offline tidak dijalankan."
    }

    startOfflineSpeech = {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
            speechStatus = "ASR offline memerlukan Android 12 atau lebih baru."
        } else if (!SpeechRecognizer.isOnDeviceRecognitionAvailable(context)) {
            speechStatus = "Layanan/model ASR on-device tidak tersedia; tidak ada fallback jaringan."
        } else {
            try {
                speechCapture?.close()
                val capture = OfflineSpeechCapture(
                    context = context,
                    onReady = { speechStatus = "Mendengarkan · pengenalan suara di perangkat" },
                    onResult = { transcript ->
                        draft = (draft.trimEnd() + " " + transcript).trim().take(96_000)
                        speechStatus = "Transkripsi lokal siap diperiksa dan dikirim melalui Terminal."
                    },
                    onFailure = { code ->
                        val failure = IllegalStateException("offline_asr_error=$code")
                        recordBug("offline-asr", failure)
                        speechStatus = "ASR offline gagal ($code); cloud fallback tidak digunakan."
                    }
                )
                speechCapture = capture
                capture.start("id-ID")
            } catch (error: Exception) {
                recordBug("offline-asr-start", error)
                speechStatus = "ASR offline tidak dapat dimulai: ${error.javaClass.simpleName}"
            }
        }
    }

    DisposableEffect(speechCapture) {
        val activeCapture = speechCapture
        onDispose { activeCapture?.close() }
    }

    val exportBackupLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("application/json")
    ) { uri ->
        val payload = pendingBackupExport
        if (uri != null && payload != null) {
            scope.launch {
                try {
                    withContext(Dispatchers.IO) {
                        context.contentResolver.openOutputStream(uri)?.use {
                            it.write(payload.toByteArray(Charsets.UTF_8))
                        } ?: error("Tidak dapat membuka file tujuan backup.")
                    }
                    backupStatus = "Backup terenkripsi berhasil disimpan."
                } catch (error: Exception) {
                    recordBug("backup-export-file", error)
                    backupStatus = "Ekspor backup gagal: ${error.javaClass.simpleName}"
                } finally {
                    pendingBackupExport = null
                }
            }
        } else {
            pendingBackupExport = null
        }
    }

    val workspaceTreeLauncher = rememberLauncherForActivityResult(
        OwnerWorkspaceTreeContract()
    ) { selection ->
        if (selection != null) {
            scope.launch {
                try {
                    workspaceStatus = withContext(Dispatchers.IO) {
                        val manager = workspaceGrantManager ?: error("Owner session is unavailable.")
                        manager.setRepositoryRootGrant(selection.uri, selection.grantedFlags)
                        manager.recoverStatus().render()
                    }
                } catch (error: Exception) {
                    recordBug("workspace-root-grant", error)
                    workspaceStatus = "workspace_root=FAILED type=${error.javaClass.simpleName}"
                }
            }
        }
    }

    val workspaceFileLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            scope.launch {
                try {
                    workspaceStatus = withContext(Dispatchers.IO) {
                        (workspaceGrantManager ?: error("Owner session is unavailable.")).addExactReadGrant(uri)
                        workspaceGrantManager?.recoverStatus()?.render() ?: "workspace_grant=UNAVAILABLE"
                    }
                } catch (error: Exception) {
                    recordBug("workspace-grant", error)
                    workspaceStatus = "workspace_grant=FAILED type=${error.javaClass.simpleName}"
                }
            }
        }
    }

    val importBackupLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            scope.launch {
                try {
                    val payload = withContext(Dispatchers.IO) {
                        context.contentResolver.openInputStream(uri)?.use { input ->
                            val bytes = input.readBytes()
                            require(bytes.size in 1..2_200_000) { "Ukuran file backup melebihi batas." }
                            String(bytes, Charsets.UTF_8)
                        } ?: error("File backup tidak dapat dibaca.")
                    }
                    backupEnvelopeToRestore = payload
                    backupPassphrase = ""
                    backupDialogMode = "restore"
                } catch (error: Exception) {
                    recordBug("backup-import-file", error)
                    backupStatus = "Pembacaan backup gagal: ${error.javaClass.simpleName}"
                }
            }
        }
    }

    val coreToolsLauncher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        if (result.resultCode == Activity.RESULT_OK) {
            val prepared = result.data?.getStringExtra(Intent.EXTRA_TEXT)
            if (!prepared.isNullOrBlank()) {
                draft = prepared.take(96_000)
                coreStatus = "Konten alat lokal siap dikirim melalui Terminal."
            }
        }
    }

    LaunchedEffect(authenticated) {
        if (authenticated) {
            workspaceStatus = withContext(Dispatchers.IO) {
                runCatching { workspaceGrantManager?.recoverStatus()?.render() ?: "workspace=NOT_CONFIGURED" }
                    .getOrElse {
                        recordBug("workspace-recovery", it)
                        "workspace_recovery=FAILED type=${it.javaClass.simpleName}"
                    }
            }
        }
    }

    fun recordConversationActivity(item: TerminalMessage) {
        if (!authenticated) return
        val incoming = item.direction == "dw_to_owner"
        scope.launch {
            withContext(Dispatchers.IO) {
                runCatching {
                    coreService?.runtime?.recordTerminalActivity(
                        if (incoming) "dw_to_owner" else "owner_to_dw",
                        if (incoming) "message_received" else "message_sent",
                        item.id.toString()
                    )
                }.onFailure { recordBug("terminal-activity-log", it) }
            }
        }
    }

    LaunchedEffect(sharedText) {
        if (!sharedText.isNullOrBlank()) {
            val incoming = sharedText.take(96_000)
            draft = when {
                draft.isBlank() -> incoming
                incoming.isBlank() -> draft
                else -> (draft.trimEnd() + "\n\n" + incoming).take(96_000)
            }
            onSharedTextConsumed()
        }
    }

    LaunchedEffect(outbox) {
        try {
            pendingOutboxCount = withContext(Dispatchers.IO) { outbox.pending().size }
        } catch (error: Exception) {
            recordBug("outbox-read", error)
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
                recordConversationActivity(item)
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

    suspend fun fetchInbox(after: Long, token: String = ownerToken): List<TerminalMessage> =
        withContext(Dispatchers.IO) {
            TerminalApi(serverUrl, token).inbox(after)
        }

    suspend fun acceptInboxForSession(
        fresh: List<TerminalMessage>,
        requestToken: String
    ): Boolean {
        if (!authenticated || ownerToken != requestToken) return false
        val cursorSaved = withContext(Dispatchers.IO) {
            if (TokenVault.load(context) != requestToken) {
                false
            } else if (fresh.isEmpty()) {
                true
            } else {
                check(TerminalInboxCursor(context).advance(fresh.maxOf { it.id })) {
                    "Riwayat inbox gagal disimpan untuk pemulihan latar belakang."
                }
                true
            }
        }
        if (!cursorSaved || !authenticated || ownerToken != requestToken) return false
        mergeMessages(fresh)
        return true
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
            recordBug("update-install", error)
            updateStatus = error.message?.take(180) ?: "Pemasangan pembaruan tidak dapat dimulai."
        }
    }

    suspend fun flushOutbox() {
        if (!authenticated || flushingOutbox || serverUrl.isBlank() || ownerToken.length < 32) return
        val requestToken = ownerToken
        flushingOutbox = true
        try {
            val pending = withContext(Dispatchers.IO) { outbox.pending() }
            if (!authenticated || ownerToken != requestToken) return
            pendingOutboxCount = pending.size
            var deliveryFailed = false
            for ((index, item) in pending.withIndex()) {
                if (!authenticated || ownerToken != requestToken) return
                try {
                    val accepted = withContext(Dispatchers.IO) {
                        TerminalApi(serverUrl, requestToken).send(item.text, item.id)
                    }
                    if (!authenticated || ownerToken != requestToken) return
                    withContext(Dispatchers.IO) { outbox.remove(item.id) }
                    if (!authenticated || ownerToken != requestToken) return
                    pendingOutboxCount = pending.size - index - 1
                    mergeMessages(listOf(accepted))
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (error: Exception) {
                    recordBug("outbox-send", error)
                    deliveryFailed = true
                    val remaining = withContext(Dispatchers.IO) { outbox.pending().size }
                    if (authenticated && ownerToken == requestToken) {
                        status = "Antrean offline · ${remaining} pesan menunggu pengiriman"
                    }
                    break
                }
            }
            if (!deliveryFailed && pending.isNotEmpty() &&
                authenticated && ownerToken == requestToken
            ) {
                status = "Pesan terkirim · antrean offline kosong"
            }
        } finally {
            flushingOutbox = false
        }
    }

    LaunchedEffect(savedOwnerToken) {
        val saved = savedOwnerToken?.takeIf { it.toByteArray(Charsets.UTF_8).size >= 32 }
        if (saved != null && OfflineOwnerSession(context).isAuthenticated()) {
            // A previously verified Owner session may use the local Core without a live gateway.
            authenticated = true
            status = "Sesi Owner lokal aktif · memulihkan Terminal dan DW Core…"
            try {
                val baselineMillis = System.currentTimeMillis()
                val inbox = fetchLatestInbox(saved)
                if (TokenVault.load(context) != saved) return@LaunchedEffect
                check(TerminalInboxCursor(context).initializeBaseline(
                    inbox.maxOfOrNull { it.id } ?: 0L,
                    baselineMillis
                )) { "Baseline notifikasi gagal disimpan." }
                mergeMessages(inbox)
                status = "Terhubung · ${inbox.size} pesan"
            } catch (error: Exception) {
                recordBug("saved-session-recovery", error)
                status = "Offline · DW Core lokal tersedia; gateway belum terjangkau."
            }
        }
        checkingSavedSession = false
    }

    LaunchedEffect(authenticated, coreService) {
        if (!authenticated) {
            coreStatus = "menunggu login Owner"
            return@LaunchedEffect
        }
        val service = coreService ?: run {
            coreStatus = "menghubungkan service…"
            return@LaunchedEffect
        }
        try {
            val runtime = withContext(Dispatchers.IO) {
                service.initializeIfAuthenticated()
            }
            if (runtime == null) {
                coreStatus = service.initializationError?.let { "inisialisasi gagal: $it" }
                    ?: "sesi Owner belum siap"
                return@LaunchedEffect
            }
            val restored = withContext(Dispatchers.IO) { runtime.history() }
            restored.flatMap { it.toTerminalMessages() }.forEach { localMessage ->
                if (messages.none { it.id == localMessage.id }) messages.add(localMessage)
            }
            while (messages.size > 500) messages.removeAt(0)
            coreStatus = "aktif · ${restored.size} task lokal"
        } catch (error: Exception) {
            recordBug("core-restore-history", error)
            coreStatus = error.message?.take(160) ?: "riwayat Core tidak dapat dipulihkan"
        }
    }

    fun refreshInbox() {
        if (!isForeground || !authenticated || serverUrl.isBlank() || ownerToken.length < 32) return
        val requestToken = ownerToken
        scope.launch {
            try {
                val fresh = fetchInbox(cursor, requestToken)
                acceptInboxForSession(fresh, requestToken)
            } catch (error: Exception) {
                recordBug("terminal-inbox-refresh", error)
                // HTTP polling remains the recovery path.
            }
        }
    }

    LaunchedEffect(serverUrl, ownerToken, authenticated, isForeground) {
        if (!isForeground || !authenticated || serverUrl.isBlank() || ownerToken.length < 32) return@LaunchedEffect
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
                    scope.launch {
                        recordBug("terminal-websocket", error)
                        status = "Real-time tidak tersedia · HTTP fallback aktif"
                    }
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

    LaunchedEffect(serverUrl, ownerToken, authenticated, isForeground) {
        if (!isForeground || !authenticated || serverUrl.isBlank() || ownerToken.length < 32) return@LaunchedEffect
        while (isActive) {
            try {
                flushOutbox()
                val requestToken = ownerToken
                val fresh = fetchInbox(cursor, requestToken)
                acceptInboxForSession(fresh, requestToken)
                if (authenticated && ownerToken == requestToken &&
                    !status.startsWith("Real-time aktif") && !status.startsWith("Antrean offline")
                ) {
                    status = "Terhubung · " + messages.size + " pesan"
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                recordBug("terminal-sync", error)
                if (authenticated) status = error.message ?: "Koneksi DW belum tersedia"
            }
            delay(5000)
        }
    }

    if (!authenticated) {
        Box(
            modifier = Modifier.fillMaxSize().safeDrawingPadding().padding(horizontal = 32.dp),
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
                    modifier = Modifier.fillMaxWidth(),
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
                                status = "Login berhasil · ${inbox.size} pesan dimuat"
                            } catch (error: Exception) {
                                recordBug("owner-login", error)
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
                Spacer(Modifier.height(16.dp))
                Button(
                    modifier = Modifier.fillMaxWidth(),
                    onClick = { context.startActivity(Intent(context, DeviceAccessActivity::class.java)) },
                    colors = ButtonDefaults.buttonColors(containerColor = MatrixDarkGreen, contentColor = MatrixGreen)
                ) { Text("Izin Perangkat & Aplikasi") }
                Button(
                    modifier = Modifier.fillMaxWidth(),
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
                Spacer(Modifier.height(24.dp))
            }
        }
    } else {
        Column(
            modifier = Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp),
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
                var menuOpen by remember { mutableStateOf(false) }
                Box {
                    TextButton(onClick = { menuOpen = true }) { Text("Menu ⋮") }
                    DropdownMenu(expanded = menuOpen, onDismissRequest = { menuOpen = false }) {
                        DropdownMenuItem(
                            text = { Text("Log aktivitas percakapan") },
                            enabled = authenticated && coreService?.runtime != null,
                            onClick = {
                                menuOpen = false
                                scope.launch {
                                    coreActivityLog = runCatching {
                                        withContext(Dispatchers.IO) { coreService?.runtime?.activityLog().orEmpty() }
                                    }.onFailure { recordBug("activity-log-load", it) }.getOrDefault(emptyList()) + coreBugLog
                                    coreActivityLogOpen = true
                                }
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Pilih root repository workspace") },
                            enabled = authenticated,
                            onClick = {
                                menuOpen = false
                                workspaceTreeLauncher.launch(null)
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Beri izin file workspace") },
                            enabled = authenticated,
                            onClick = {
                                menuOpen = false
                                workspaceFileLauncher.launch(arrayOf("text/*", "application/json", "application/octet-stream"))
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Audit file workspace") },
                            enabled = authenticated && coreService?.runtime != null,
                            onClick = {
                                menuOpen = false
                                scope.launch {
                                    try {
                                        workspacePreview = withContext(Dispatchers.IO) {
                                            val manager = workspaceGrantManager ?: error("Owner session is unavailable.")
                                            val grants = manager.exactGrantedUris().sortedBy { it.toString() }
                                            val root = manager.repositoryRootUri()
                                            val rootLine = root?.let { "repository_root=RECOVERED" } ?: "repository_root=UNAVAILABLE"
                                            val treeEntries = if (root != null) manager.listRepositoryFiles() else emptyList()
                                            val treeLines = if (treeEntries.isEmpty()) {
                                                "repository_source_files=0"
                                            } else {
                                                treeEntries.take(64).joinToString("\\n") { entry ->
                                                    val bytes = manager.readRepositoryFile(entry.relativePath)
                                                    val digest = java.security.MessageDigest.getInstance("SHA-256")
                                                        .digest(bytes).joinToString("") { "%02x".format(it.toInt() and 0xff) }
                                                    "PATH=${entry.relativePath} bytes=${bytes.size} sha256=$digest"
                                                }
                                            }
                                            val exactLines = if (grants.isEmpty()) "exact_document_grants=0" else
                                                grants.take(32).joinToString("\\n") { uri ->
                                                    val bytes = manager.readExact(uri)
                                                    val digest = java.security.MessageDigest.getInstance("SHA-256")
                                                        .digest(bytes).joinToString("") { "%02x".format(it.toInt() and 0xff) }
                                                    "URI=${uri.toString().take(160)} bytes=${bytes.size} sha256=$digest"
                                                }
                                            rootLine + " root_source_files=${treeEntries.size}\\n" + treeLines + "\\n" + exactLines
                                        }
                                    } catch (error: Exception) {
                                        recordBug("workspace-audit", error)
                                        workspacePreview = "Audit workspace gagal: ${error.javaClass.simpleName}"
                                    }
                                }
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Cabut semua izin workspace") },
                            enabled = authenticated,
                            onClick = {
                                menuOpen = false
                                scope.launch {
                                    try {
                                        workspaceStatus = withContext(Dispatchers.IO) {
                                            (workspaceGrantManager ?: error("Owner session is unavailable.")).revokeAll()
                                            workspaceGrantManager?.recoverStatus()?.render() ?: "workspace=NOT_CONFIGURED"
                                        }
                                    } catch (error: Exception) {
                                        recordBug("workspace-revoke", error)
                                        workspaceStatus = "workspace_revoke=FAILED"
                                    }
                                }
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Backup pengetahuan terenkripsi") },
                            enabled = authenticated && coreService?.runtime != null,
                            onClick = {
                                menuOpen = false
                                backupPassphrase = ""
                                backupDialogMode = "export"
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Pulihkan backup pengetahuan") },
                            enabled = authenticated && coreService?.runtime != null,
                            onClick = {
                                menuOpen = false
                                importBackupLauncher.launch(arrayOf("application/json", "text/plain"))
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Lihat konflik backup") },
                            enabled = authenticated && coreService?.runtime != null,
                            onClick = {
                                menuOpen = false
                                scope.launch {
                                    val entries = runCatching {
                                        withContext(Dispatchers.IO) {
                                            coreService?.runtime?.knowledgeQuarantineSummary().orEmpty()
                                        }
                                    }.onFailure { recordBug("backup-quarantine-list", it) }.getOrDefault(emptyList())
                                    quarantinePreview = if (entries.isEmpty()) {
                                        "Tidak ada konflik backup yang menunggu pemeriksaan."
                                    } else {
                                        "Konflik backup yang dikarantina: ${entries.size}\\n" + entries.joinToString("\\n")
                                    }
                                }
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Core Tools") },
                            enabled = !coreBusy,
                            onClick = {
                                menuOpen = false
                                coreToolsLauncher.launch(
                                    Intent(context, OfflineCoreActivity::class.java)
                                )
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Perangkat") },
                            onClick = {
                                menuOpen = false
                                deviceReport = try {
                                    DeviceCapabilities.capture(context).toDisplayText()
                                } catch (error: Exception) {
                                    recordBug("device-capabilities", error)
                                    "Informasi kemampuan perangkat tidak dapat dibaca."
                                }
                            }
                        )
                        DropdownMenuItem(
                            text = { Text(if (updateBusy) "Memeriksa…" else "Periksa pembaruan") },
                            enabled = !updateBusy,
                            onClick = {
                                menuOpen = false
                                checkForUpdates()
                            }
                        )
                        DropdownMenuItem(
                            text = { Text("Keluar") },
                            onClick = {
                                menuOpen = false
                                TerminalInboxSyncWorker.cancel(context)
                                OutboxFlushWorker.cancel(context)
                                coreService?.runtime?.cancelGeneration()
                                // Owner logout ends the workspace grant lifecycle as well:
                                // remove the encrypted allowlist and release persisted SAF reads.
                                runCatching { workspaceGrantManager?.revokeAll() }
                                    .onFailure { recordBug("workspace-grant-logout-revoke", it) }
                                coreService?.closeRuntime()
                                TokenVault.clear(context)
                                ownerToken = ""
                                draft = ""
                                coreStreamingText = ""
                                authenticated = false
                                messages.clear()
                                cursor = 0L
                                status = "Akses dihapus dari perangkat"
                            }
                        )
                    }
                }
            }
            Text(status, style = MaterialTheme.typography.bodySmall, color = MatrixGreen)
            Text("DW Core: $coreStatus", style = MaterialTheme.typography.labelSmall, color = MatrixGreen)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Workspace: $workspaceStatus", modifier = Modifier.weight(1f),
                    style = MaterialTheme.typography.labelSmall, color = MatrixGreen)
                TextButton(onClick = { copyToClipboard("Status workspace", workspaceStatus) }) {
                    Text("⧉", fontSize = 12.sp, color = MatrixGreen)
                }
            }
            Text("Antrean offline lama: $pendingOutboxCount", style = MaterialTheme.typography.labelSmall, color = MatrixGreen)
            downloadedUpdate?.let {
                Button(onClick = { installDownloadedUpdate() }) { Text("Pasang ${it.versionName}") }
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
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    if (item.direction == "dw_to_owner") "DW" else "Saya",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MatrixGreen
                                )
                                Spacer(Modifier.weight(1f))
                                TextButton(onClick = { copyToClipboard("Pesan Terminal", item.text) }) {
                                    Text("⧉", fontSize = 13.sp, color = MatrixGreen)
                                }
                            }
                            Text(item.text, color = Color.White)
                            Text(
                                item.createdAt,
                                style = MaterialTheme.typography.labelSmall,
                                color = MatrixGreen.copy(alpha = 0.7f)
                            )
                        }
                    }
                }
            }
            if (coreBusy) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        if (coreStreamingText.isBlank()) "DW Core sedang memproses…" else "DW: $coreStreamingText",
                        modifier = Modifier.weight(1f),
                        color = MatrixGreen,
                        style = MaterialTheme.typography.bodySmall
                    )
                    TextButton(onClick = {
                        coreService?.runtime?.cancelGeneration()
                        coreStatus = "permintaan pembatalan dikirim ke DW Core"
                    }) { Text("Hentikan") }
                }
            }
            Row(
                modifier = Modifier.fillMaxWidth()
                    .background(Color(0xFF151B15), RoundedCornerShape(32.dp))
                    .padding(4.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it.take(96_000) },
                    modifier = Modifier.weight(1f),
                    label = { Text("Pesan untuk DW", color = Color.White) },
                    minLines = 2,
                    enabled = !coreBusy,
                    textStyle = TextStyle(color = Color.White),
                    colors = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                        focusedTextColor = Color.White,
                        unfocusedTextColor = Color.White,
                        focusedLabelColor = Color.White,
                        unfocusedLabelColor = Color.White,
                        focusedBorderColor = Color.Transparent,
                        unfocusedBorderColor = Color.Transparent
                    ),
                    shape = RoundedCornerShape(32.dp)
                )
                TextButton(
                    enabled = !coreBusy,
                    onClick = {
                        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) ==
                            android.content.pm.PackageManager.PERMISSION_GRANTED
                        ) startOfflineSpeech() else speechPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                    }
                ) { Text("🎙", fontSize = 18.sp, color = MatrixGreen) }
                Button(
                    enabled = authenticated && coreService?.runtime != null && !coreBusy && draft.isNotBlank(),
                    modifier = Modifier.size(52.dp),
                    onClick = {
                        val textToSend = draft.trim()
                        val runtime = coreService?.runtime
                        if (runtime == null) {
                            coreStatus = coreService?.initializationError?.let { "inisialisasi gagal: $it" }
                                ?: "runtime lokal belum siap"
                        } else if (textToSend.isNotEmpty()) {
                            draft = ""
                            coreBusy = true
                            coreStreamingText = ""
                            coreStatus = "menerima tugas lokal…"
                            val submissionToken = ownerToken
                            val pendingId = -System.nanoTime().coerceAtLeast(1L)
                            messages.add(TerminalMessage(pendingId, "owner_to_dw", textToSend, "Core · menunggu"))
                            scope.launch {
                                try {
                                    val reply = withContext(Dispatchers.IO) {
                                        runtime.submit(
                                            text = textToSend,
                                            onOutputDelta = { delta ->
                                                scope.launch(Dispatchers.Main.immediate) {
                                                    if (authenticated && ownerToken == submissionToken) {
                                                        coreStreamingText += delta
                                                    }
                                                }
                                            },
                                            onLifecycleEvent = { event ->
                                                scope.launch(Dispatchers.Main.immediate) {
                                                    if (authenticated && ownerToken == submissionToken) {
                                                        coreStatus = event.take(180)
                                                    }
                                                }
                                            }
                                        )
                                    }
                                    if (!authenticated || ownerToken != submissionToken) return@launch
                                    messages.removeAll { it.id == pendingId }
                                    reply.toTerminalMessages().forEach { localMessage ->
                                        if (messages.none { it.id == localMessage.id }) messages.add(localMessage)
                                    }
                                    while (messages.size > 500) messages.removeAt(0)
                                    coreStatus = "task ${reply.state.lowercase()} · ${reply.taskId.take(8)}"
                                    status = "Diproses oleh DW Core lokal"
                                } catch (cancelled: CancellationException) {
                                    if (authenticated && ownerToken == submissionToken) {
                                        coreStatus = "pengiriman dibatalkan oleh lifecycle aplikasi"
                                    }
                                    throw cancelled
                                } catch (error: Exception) {
                                    recordBug("core-submit", error)
                                    if (authenticated && ownerToken == submissionToken) {
                                        coreStatus = error.message?.take(180) ?: "permintaan Core gagal"
                                        messages.add(
                                            TerminalMessage(
                                                -System.nanoTime().coerceAtLeast(1L),
                                                "dw_to_owner",
                                                "DW Core gagal memproses permintaan ini: ${error::class.java.simpleName}.",
                                                "Core · gagal"
                                            )
                                        )
                                    }
                                } finally {
                                    coreBusy = false
                                    coreStreamingText = ""
                                }
                            }
                        }
                    },
                    shape = RoundedCornerShape(50),
                    contentPadding = androidx.compose.foundation.layout.PaddingValues(0.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MatrixGreen,
                        contentColor = MatrixBlack,
                        disabledContainerColor = MatrixDarkGreen,
                        disabledContentColor = MatrixGreen
                    )
                ) { Text(if (coreBusy) "…" else "➤", fontSize = 21.sp) }
            }
            Text(speechStatus, style = MaterialTheme.typography.labelSmall, color = MatrixGreen)
        }
    }

    if (workspacePreview != null) {
        AlertDialog(
            onDismissRequest = { workspacePreview = null },
            title = { Text("Audit file workspace") },
            text = {
                Column {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                        TextButton(onClick = { copyToClipboard("Audit workspace", workspacePreview.orEmpty()) }) {
                            Text("⧉", color = MatrixGreen)
                        }
                    }
                    SelectionContainer { Text(workspacePreview.orEmpty(), color = Color.White) }
                }
            },
            confirmButton = { TextButton(onClick = { workspacePreview = null }) { Text("Tutup") } },
            containerColor = Color(0xFF050805),
            titleContentColor = MatrixGreen,
            textContentColor = Color.White
        )
    }

    if (backupDialogMode != null) {
        AlertDialog(
            onDismissRequest = {
                backupPassphrase = ""
                backupEnvelopeToRestore = null
                backupDialogMode = null
            },
            title = { Text(if (backupDialogMode == "export") "Buat backup terenkripsi" else "Pulihkan backup terenkripsi") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        if (backupDialogMode == "export")
                            "Buat file backup pengetahuan Core. Gunakan passphrase minimal 12 karakter dan simpan terpisah."
                        else
                            "Data baru akan dipulihkan ke CoreStore. Entri dengan ID sama tetapi isi berbeda akan masuk karantina, tidak menimpa data lokal.",
                        color = Color.White
                    )
                    OutlinedTextField(
                        value = backupPassphrase,
                        onValueChange = { backupPassphrase = it.take(256) },
                        label = { Text("Passphrase backup") },
                        visualTransformation = PasswordVisualTransformation(),
                        singleLine = true,
                        textStyle = TextStyle(color = Color.White),
                        colors = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                            focusedTextColor = Color.White,
                            unfocusedTextColor = Color.White,
                            focusedLabelColor = Color.White,
                            unfocusedLabelColor = Color.White
                        )
                    )
                    Text(backupStatus, color = Color.White.copy(alpha = 0.75f), style = MaterialTheme.typography.bodySmall)
                }
            },
            confirmButton = {
                TextButton(
                    enabled = backupPassphrase.length >= 12,
                    onClick = {
                        val mode = backupDialogMode
                        val passphrase = backupPassphrase.toCharArray()
                        backupPassphrase = ""
                        if (mode == "export") {
                            scope.launch {
                                try {
                                    val envelope = withContext(Dispatchers.IO) {
                                        coreService?.runtime?.exportKnowledgeBackup(passphrase)
                                            ?: error("DW Core belum tersedia.")
                                    }
                                    pendingBackupExport = envelope
                                    backupDialogMode = null
                                    exportBackupLauncher.launch("dw-knowledge-backup.json")
                                } catch (error: Exception) {
                                    recordBug("backup-export", error)
                                    backupStatus = "Ekspor backup gagal: ${error.javaClass.simpleName}"
                                }
                            }
                        } else {
                            val envelope = backupEnvelopeToRestore
                            scope.launch {
                                try {
                                    val result = withContext(Dispatchers.IO) {
                                        coreService?.runtime?.restoreKnowledgeBackup(envelope ?: error("File backup tidak tersedia."), passphrase)
                                            ?: error("DW Core belum tersedia.")
                                    }
                                    backupStatus = result
                                    backupEnvelopeToRestore = null
                                    backupDialogMode = null
                                } catch (error: Exception) {
                                    recordBug("backup-restore", error)
                                    backupStatus = "Pemulihan backup gagal: ${error.javaClass.simpleName}"
                                }
                            }
                        }
                    }
                ) { Text(if (backupDialogMode == "export") "Ekspor" else "Pulihkan") }
            },
            dismissButton = {
                TextButton(onClick = {
                    backupPassphrase = ""
                    backupEnvelopeToRestore = null
                    backupDialogMode = null
                }) { Text("Batal") }
            },
            containerColor = Color(0xFF050805),
            titleContentColor = MatrixGreen,
            textContentColor = Color.White
        )
    }

    if (quarantinePreview != null) {
        AlertDialog(
            onDismissRequest = { quarantinePreview = null },
            title = { Text("Karantina konflik backup") },
            text = {
                Column {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                        TextButton(onClick = {
                            copyToClipboard("Konflik backup DW", quarantinePreview.orEmpty())
                        }) { Text("⧉", color = MatrixGreen) }
                    }
                    SelectionContainer {
                        Text(quarantinePreview.orEmpty(), color = Color.White, style = MaterialTheme.typography.bodySmall)
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { quarantinePreview = null }) { Text("Tutup") }
            },
            containerColor = Color(0xFF050805),
            titleContentColor = MatrixGreen,
            textContentColor = Color.White
        )
    }

    if (coreActivityLogOpen) {
        AlertDialog(
            onDismissRequest = { coreActivityLogOpen = false },
            title = { Text("Log aktivitas percakapan DW") },
            text = {
                Column(Modifier.verticalScroll(rememberScrollState())) {
                    Text(
                        if (coreActivityLog.isEmpty()) "Belum ada event task tersimpan pada Core lokal."
                        else coreActivityLog.joinToString("\n"),
                        style = MaterialTheme.typography.bodySmall,
                        color = MatrixGreen
                    )
                }
            },
            confirmButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TextButton(onClick = {
                        scope.launch {
                            coreActivityLog = runCatching {
                                withContext(Dispatchers.IO) { coreService?.runtime?.activityLog().orEmpty() }
                            }.getOrDefault(coreActivityLog)
                        }
                    }) { Text("Muat ulang") }
                    TextButton(onClick = {
                        copyToClipboard("Log aktivitas dan bug DW", (coreActivityLog + coreBugLog).distinct().joinToString("\\n"))
                    }) { Text("⧉", color = MatrixGreen) }
                    TextButton(onClick = { coreActivityLogOpen = false }) { Text("Tutup") }
                }
            }
        )
    }
    deviceReport?.let { report ->
        AlertDialog(
            onDismissRequest = { deviceReport = null },
            title = { Text("Kemampuan Perangkat") },
            text = {
                Column {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                        TextButton(onClick = { copyToClipboard("Laporan perangkat", report) }) { Text("⧉", color = MatrixGreen) }
                    }
                    SelectionContainer { Text(report, color = Color.White) }
                }
            },
            confirmButton = {
                Button(onClick = { deviceReport = null }) { Text("Tutup") }
            },
            containerColor = Color(0xFF050805),
            titleContentColor = MatrixGreen,
            textContentColor = Color.White
        )
    }
}
