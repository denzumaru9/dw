package id.dw.terminal

import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.material3.TextButton
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.DropdownMenu
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.Box
import androidx.activity.compose.BackHandler
import android.content.Intent
import android.content.ComponentName
import android.content.ClipboardManager
import android.content.ClipData
import android.content.ServiceConnection
import android.os.Bundle
import android.os.IBinder
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.rememberDrawerState
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import id.dw.terminal.core.CoreReply
import id.dw.terminal.core.DwCoreRuntime
import id.dw.terminal.core.brain.BrainMediaProcessor
import id.dw.terminal.core.brain.MediaEvidenceManifest
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

class OfflineCoreActivity : ComponentActivity() {
    private sealed class CoreServiceState {
        object Starting : CoreServiceState()
        data class Ready(val runtime: DwCoreRuntime) : CoreServiceState()
        data class Failed(val reason: String) : CoreServiceState()
    }

    private val coreServiceState = mutableStateOf<CoreServiceState>(CoreServiceState.Starting)
    private var serviceBound = false
    private var boundCore: DwCoreRuntime? = null
    private var submissionPrepared = false
    private var activeSubmission = false
    private val serviceConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName, binder: IBinder) {
            val service = (binder as? DwCoreService.LocalBinder)?.service()
            val runtime = service?.runtime
            boundCore = runtime
            coreServiceState.value = if (runtime != null) {
                CoreServiceState.Ready(runtime)
            } else {
                CoreServiceState.Failed(
                    "Inisialisasi Core gagal: ${service?.initializationError ?: "service_unavailable"}. Data tetap dikunci."
                )
            }
        }

        override fun onServiceDisconnected(name: ComponentName) {
            boundCore = null
            coreServiceState.value = CoreServiceState.Failed("Core lifecycle service terputus; buka ulang DW Core untuk pemulihan aman.")
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (!OfflineOwnerSession(this).isAuthenticated()) {
            setContent {
                DwTheme {
                    Surface(modifier = Modifier.fillMaxSize()) {
                        Column(
                            modifier = Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp),
                            verticalArrangement = Arrangement.Center
                        ) {
                            Text("DW Core terkunci", style = MaterialTheme.typography.headlineSmall)
                            Text(
                                "Untuk membuat identitas Owner lokal, login sekali melalui gateway DW. " +
                                    "Setelah login berhasil, Core dapat digunakan offline hingga 30 hari. " +
                                    "Sesi yang kedaluwarsa harus diverifikasi ulang saat online."
                            )
                            Button(
                                onClick = {
                                    startActivity(Intent(this@OfflineCoreActivity, MainActivity::class.java))
                                    finish()
                                }
                            ) { Text("Buka halaman login DW") }
                        }
                    }
                }
            }
            return
        }
        setContent {
            when (val state = coreServiceState.value) {
                CoreServiceState.Starting -> DwTheme {
                    Surface(modifier = Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp), verticalArrangement = Arrangement.Center) {
                            Text("Memulai DW Core lokal…")
                            Text("Inisialisasi hanya berjalan di perangkat; gateway tidak diperlukan.")
                        }
                    }
                }
                is CoreServiceState.Ready -> CoreContent(state.runtime)
                is CoreServiceState.Failed -> DwTheme {
                    Surface(modifier = Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize().safeDrawingPadding().padding(24.dp), verticalArrangement = Arrangement.Center) {
                            Text("DW Core belum siap", style = MaterialTheme.typography.headlineSmall)
                            Text(state.reason)
                            Button(onClick = { finish() }) { Text("Kembali") }
                        }
                    }
                }
            }
        }
        serviceBound = bindService(
            Intent(this, DwCoreService::class.java),
            serviceConnection,
            BIND_AUTO_CREATE
        )
        if (!serviceBound) {
            coreServiceState.value = CoreServiceState.Failed("Android tidak dapat mengikat DW Core lifecycle service.")
        }
    }



    @androidx.compose.runtime.Composable
    private fun CoreContent(core: DwCoreRuntime) {
            val toolsOnly = true
            DwTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val messages = remember { mutableStateListOf<CoreReply>() }
                    val messageListState = rememberLazyListState()
                    val scope = rememberCoroutineScope()
                    val clipboard = remember { getSystemService(CLIPBOARD_SERVICE) as ClipboardManager }
                    var draft by remember { mutableStateOf(intent.getStringExtra(Intent.EXTRA_TEXT)?.take(96_000).orEmpty()) }
                    var busy by remember { mutableStateOf(false) }
                    var nativeTaskActive by remember { mutableStateOf(false) }
                    var generating by remember { mutableStateOf(false) }
                    var streamingText by remember { mutableStateOf("") }
                    var diagnosticsReport by remember { mutableStateOf<String?>(null) }
                    var logDialogOpen by remember { mutableStateOf(false) }
                    val logEntries = remember { mutableStateListOf<String>() }
                    val logSessionStartedAt = remember { SystemClock.elapsedRealtime() }
                    var processingStage by remember { mutableStateOf("") }
                    val drawerState = rememberDrawerState(initialValue = DrawerValue.Closed)
                    fun appendLog(event: String) {
                        val elapsed = SystemClock.elapsedRealtime()
                        logEntries += "+${elapsed - logSessionStartedAt}ms  $event"
                        while (logEntries.size > 250) logEntries.removeAt(0)
                    }
                    fun returnToTerminal(command: String) {
                        setResult(RESULT_OK, Intent().putExtra(Intent.EXTRA_TEXT, command.take(96_000)))
                        finish()
                    }
                    fun copyText(label: String, value: String) {
                        clipboard.setPrimaryClip(ClipData.newPlainText(label, value))
                        appendLog("CLIPBOARD_COPY source=$label chars=${value.length}")
                    }
                    var modelStatus by remember { mutableStateOf("") }
                    var preparedSourceBundle by remember { mutableStateOf<String?>(null) }

                    val mediaProcessor = remember { BrainMediaProcessor(this@OfflineCoreActivity) }
                    DisposableEffect(mediaProcessor) {
                        onDispose { mediaProcessor.close() }
                    }
                    val mediaPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
                        if (uris.isNotEmpty() && !busy && !nativeTaskActive) {
                            busy = true
                            scope.launch {
                                try {
                                    val extracted = withContext(Dispatchers.IO) {
                                        uris.take(8).mapIndexed { index, uri ->
                                            val name = contentResolver.query(
                                                uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),
                                                null, null, null
                                            )?.use { cursor ->
                                                if (cursor.moveToFirst()) cursor.getString(0) else null
                                            } ?: "media-${index + 1}"
                                            mediaProcessor.extract(uri, name)
                                        }
                                    }
                                    val readable = extracted.filter { it.text.isNotBlank() }
                                    val text = readable.joinToString("\n\n") {
                                        val safeLabel = it.name.substringAfterLast('/').substringAfterLast('\\').take(160)
                                        val manifest = it.contentSha256?.let { digest ->
                                            MediaEvidenceManifest.create(
                                                sourceLabel = safeLabel,
                                                mimeType = it.mimeType,
                                                extractionStatus = it.status,
                                                inputSha256 = digest,
                                                extractedText = it.text
                                            ).auditLine()
                                        } ?: "media source=$safeLabel provenance=explicit_document_picker digest=unavailable"
                                        "[$safeLabel · ${it.status}]\n$manifest\n${it.text}"
                                    }.take(3_300)
                                    if (text.isNotBlank()) {
                                        val command = "/summarize-and-actions\n$text"
                                        if (toolsOnly) returnToTerminal(command) else draft = command
                                        modelStatus = "Ekstraksi media lokal selesai. Teks OCR dibatasi 3.300 karakter untuk pemrosesan Core."
                                    } else {
                                        modelStatus = extracted.joinToString("\n") { "${it.name}: ${it.status} — ${it.detail}" }
                                    }
                                } catch (error: Exception) {
                                    modelStatus = error.message ?: "Ekstraksi media lokal gagal dengan aman."
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    }

                    val sourcePicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
                        if (uris.isNotEmpty() && !busy && !nativeTaskActive) {
                            busy = true
                            scope.launch {
                                try {
                                    val bundle = withContext(Dispatchers.IO) {
                                        require(uris.size <= 8) { "Pilih maksimal 8 file source." }
                                        uris.mapIndexed { index, uri ->
                                            val name = contentResolver.query(
                                                uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME),
                                                null, null, null
                                            )?.use { cursor ->
                                                if (cursor.moveToFirst()) cursor.getString(0) else null
                                            } ?: "source-${index + 1}.txt"
                                            val extension = name.substringAfterLast('.', "").lowercase()
                                            require(extension in setOf("py", "pyi", "kt", "kts", "java", "js", "jsx", "ts", "tsx", "sql", "json", "xml", "md", "txt", "yaml", "yml", "toml", "gradle", "properties", "sh", "c", "h", "cpp", "hpp")) {
                                                "File $name bukan source teks yang didukung."
                                            }
                                            val source = contentResolver.openInputStream(uri)?.use { stream ->
                                                val reader = stream.bufferedReader(Charsets.UTF_8)
                                                val output = StringBuilder()
                                                val buffer = CharArray(4096)
                                                while (true) {
                                                    val count = reader.read(buffer)
                                                    if (count < 0) break
                                                    require(output.length + count <= 24_000) { "File $name melebihi 24.000 karakter." }
                                                    output.append(buffer, 0, count)
                                                }
                                                output.toString()
                                            } ?: throw IllegalArgumentException("Tidak dapat membaca $name.")
                                            require(source.isNotBlank() && !source.contains('\u0000')) { "File $name kosong atau bukan source teks." }
                                            val safeName = name.replace(Regex("[^A-Za-z0-9_.-]"), "_").take(100)
                                            "=== FILE: ${index + 1}-$safeName ===\n$source"
                                        }.joinToString("\n")
                                    }
                                    require(bundle.length <= 96_000) { "Bundle melebihi 96.000 karakter." }
                                    if (toolsOnly) {
                                        preparedSourceBundle = bundle
                                    } else {
                                        draft = "/repo-audit\n" + bundle
                                    }
                                    modelStatus = "Source siap diaudit · ${uris.size} file · lokal · tidak dieksekusi."
                                } catch (error: Exception) {
                                    modelStatus = error.message ?: "Impor source gagal dengan aman."
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    }

                    LaunchedEffect(messages.size) {
                        if (messages.isNotEmpty()) messageListState.animateScrollToItem(messages.lastIndex)
                    }

                    LaunchedEffect(generating) {
                        if (generating) {
                            delay(185_000L)
                            if (generating) {
                                appendLog("UI_WATCHDOG timeout_ms=185000 action=cancel_core_task")
                                processingStage = "Batas waktu terlampaui · DW Core diminta membatalkan tugas; UI tetap dapat digunakan"
                                modelStatus = "Tugas melewati batas waktu. DW Core sedang membatalkan operasi; pengiriman baru ditahan sampai aman."
                                busy = false
                                core.cancelGeneration()
                            }
                        }
                    }

                    LaunchedEffect(Unit) {
                        if (!toolsOnly) {
                            runCatching {
                                val previous = withContext(Dispatchers.IO) { core.history() }
                                messages.addAll(previous)
                            }.onFailure { error ->
                                modelStatus = "Core belum dapat memulihkan riwayat: ${error::class.java.simpleName}. Data terenkripsi tetap terkunci."
                            }
                        }
                    }

                    BackHandler(enabled = drawerState.isOpen) { scope.launch { drawerState.close() } }

                    ModalNavigationDrawer(
                        drawerState = drawerState,
                        drawerContent = {
                            ModalDrawerSheet {
                                Column(
                                    Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(12.dp)
                                ) {
                                    Text(if (toolsOnly) "DW Core Tools" else "Menu DW Core", style = MaterialTheme.typography.titleLarge)
                                    Text("OCR media, impor source, knowledge lokal, dan diagnostik", style = MaterialTheme.typography.bodySmall)
                        Button(onClick = { startActivity(Intent(this@OfflineCoreActivity, DeviceAccessActivity::class.java)) }) { Text("Izin perangkat & aplikasi") }
                        Button(
                            onClick = {
                                if (!busy) {
                                    busy = true
                                    scope.launch {
                                        try {
                                            diagnosticsReport = withContext(Dispatchers.IO) {
                                                val coreState = core.diagnostics()
                                                val device = DeviceCapabilities.capture(this@OfflineCoreActivity)
                                                buildString {
                                                    appendLine("Owner offline session: ${if (coreState.ownerSessionActive) "active" else "locked"}")
                                                    appendLine("Generative model path: disabled by Core/Brain architecture")
                                                    appendLine("Model loaded: ${coreState.modelLoaded}")
                                                    appendLine("Model SHA-256: ${coreState.modelSha256 ?: "not loaded"}")
                                                    appendLine("Task rows: ${coreState.taskCount}")
                                                    appendLine("Checkpoint rows: ${coreState.checkpointCount}")
                                                    appendLine("Task journal events: ${coreState.eventCount}")
                                                    appendLine("Brain reconciled events: ${coreState.brainJournalEvents}")
                                                    appendLine("Brain unresolved / blocked / accepted / cancelled: ${coreState.brainUnresolvedTaskCount} / ${coreState.brainBlockedTaskCount} / ${coreState.brainAcceptedTaskCount} / ${coreState.brainCancelledTaskCount}")
                                                    appendLine("Encrypted Brain snapshots: ${coreState.brainSnapshotCount} · invalid: ${coreState.brainSnapshotInvalidCount}")
                                                    appendLine("Brain objectives accepted / total: ${coreState.brainAcceptedObjectiveCount} / ${coreState.brainObjectiveCount}")
                                                    appendLine("Knowledge rows: ${coreState.knowledgeCount}")
                                                    appendLine("SQLite quick_check: ${coreState.databaseIntegrity}")
                                                    appendLine("High/critical capabilities: disabled (fail-closed)")
                                                    appendLine()
                                                    append(device.toDisplayText())
                                                }
                                            }
                                        } catch (error: Exception) {
                                            diagnosticsReport = "Diagnostik gagal dengan aman: ${error::class.java.simpleName}."
                                        } finally {
                                            busy = false
                                        }
                                    }
                                }
                            },
                            enabled = !busy && !nativeTaskActive
                        ) { Text("Diagnostik lokal") }
                        Text("Mode offline · DW Core-first · Brain deterministik · tanpa model generatif atau fallback jaringan")
                        Text("DW Core: ACTIVE · DW Brain: ACTIVE · Qwen: DISABLED")
                        Text("Memori lokal terenkripsi: /remember <catatan> · /recall <kata kunci>")
                        Text("Karangan eksperimen (jaringan saraf kecil di HP): /karang <topik>")
                        Text("Brain: percakapan, domain knowledge, diagnosis, perencanaan deterministik, source review, repository/architecture audit, SQL migration review, code extraction, serta OCR lokal gambar/PDF/video. Pembuatan kode generatif dan transkripsi audio belum tersedia.")
                        Text("Semua tugas melewati Core task ledger, policy gate, bounded executor, evidence verifier, dan persistence. Operasi HIGH/CRITICAL tetap ditolak.")
                        Text("Adapter Qwen dan impor GGUF dinonaktifkan. Permintaan yang membutuhkan generasi kode akan menghasilkan rencana/rekomendasi deterministik, bukan patch otomatis.")
                        Text("DW Core Brain aktif. Tidak ada model yang perlu diimpor atau dimuat.", style = MaterialTheme.typography.bodySmall)

                        

                                    Text("Pesan percakapan dibatasi 3.400 karakter. Bundle audit source dibatasi 96.000 karakter; gunakan format === FILE: relative/path === sebelum setiap source file.", style = MaterialTheme.typography.bodySmall)
                                    TextButton(onClick = {
                                        if (generating) {
                                            appendLog("LEAVE_SCREEN_CANCEL_REQUESTED")
                                            core.cancelGeneration()
                                        }
                                        finish()
                                    }) { Text("Kembali") }
                                    Button(onClick = { logDialogOpen = true }, modifier = Modifier.fillMaxWidth()) {
                                        Text("Log aktivitas (${logEntries.size})")
                                    }
                                }
                            }
                        }
                    ) {
                    Column(
                        Modifier.fillMaxSize().safeDrawingPadding().padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = androidx.compose.ui.Alignment.CenterVertically
                        ) {
                            TextButton(onClick = { scope.launch { drawerState.open() } }) { Text("☰", style = MaterialTheme.typography.titleLarge) }
                            Column(Modifier.weight(1f)) {
                                Text(if (toolsOnly) "DW Core Tools" else "DW Core", style = MaterialTheme.typography.titleLarge)
                                Text(
                                    if (toolsOnly) "Alat lokal · OCR · source intake · diagnostik"
                                    else "Offline · Core Brain aktif · generative inference disabled",
                                    style = MaterialTheme.typography.bodySmall
                                )
                            }
                        }
                        if (!toolsOnly) {
                        LazyColumn(
                            state = messageListState,
                            modifier = Modifier.weight(1f),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            items(messages, key = { it.taskId }) { item ->
                                Column(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.End
                                    ) {
                                        Surface(
                                            color = MaterialTheme.colorScheme.primaryContainer,
                                            shape = MaterialTheme.shapes.large,
                                            modifier = Modifier.fillMaxWidth(0.88f)
                                        ) {
                                            Text(
                                                item.userText,
                                                modifier = Modifier.padding(14.dp),
                                                color = MaterialTheme.colorScheme.onPrimaryContainer,
                                                style = MaterialTheme.typography.bodyLarge
                                            )
                                        }
                                    }
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.End
                                    ) {
                                        TextButton(onClick = {
                                            copyText("DW Core - pesan pengguna", item.userText)
                                        }) { Text("Salin pesan") }
                                    }
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.Start
                                    ) {
                                        Surface(
                                            color = MaterialTheme.colorScheme.surfaceVariant,
                                            shape = MaterialTheme.shapes.large,
                                            modifier = Modifier.fillMaxWidth(0.94f)
                                        ) {
                                            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                                Text(
                                                    "DW · ${item.state}",
                                                    style = MaterialTheme.typography.labelMedium,
                                                    color = MaterialTheme.colorScheme.secondary
                                                )
                                                Text(
                                                    item.assistantText,
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                    style = MaterialTheme.typography.bodyLarge
                                                )
                                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                                    TextButton(onClick = {
                                                        copyText("DW Core - jawaban", item.assistantText)
                                                    }) { Text("Salin jawaban") }
                                                    TextButton(onClick = {
                                                        copyText(
                                                            "DW Core - percakapan",
                                                            "Kamu: ${item.userText}\nDW [${item.state}]: ${item.assistantText}"
                                                        )
                                                    }) { Text("Salin percakapan") }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        }
                        if (!toolsOnly && generating) {
                            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                CircularProgressIndicator()
                                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                    Text("Status: $processingStage", style = MaterialTheme.typography.labelLarge)
                                    Text(
                                        if (streamingText.isEmpty()) "DW sedang menyiapkan jawaban lokal…"
                                        else "DW (menjawab): $streamingText",
                                        style = MaterialTheme.typography.bodyMedium,
                                    )
                                }
                            }
                        }
                        var toolsOpen by remember { mutableStateOf(false) }
                        Box {
                            TextButton(
                                onClick = { toolsOpen = true },
                                enabled = !busy && !nativeTaskActive
                            ) { Text("+ Lampiran") }
                            DropdownMenu(expanded = toolsOpen, onDismissRequest = { toolsOpen = false }) {
                                DropdownMenuItem(
                                    text = { Text("Analisis media lokal (OCR)") },
                                    onClick = {
                                        toolsOpen = false
                                        mediaPicker.launch(arrayOf("image/*", "application/pdf", "video/*", "audio/*"))
                                    }
                                )
                                DropdownMenuItem(
                                    text = { Text("Pilih source untuk audit") },
                                    onClick = {
                                        toolsOpen = false
                                        sourcePicker.launch(arrayOf("text/*", "application/octet-stream"))
                                    }
                                )
                                DropdownMenuItem(
                                    text = { Text("Jadikan knowledge lokal") },
                                    onClick = {
                                        toolsOpen = false
                                        if (toolsOnly) {
                                            preparedSourceBundle?.let { returnToTerminal("/knowledge-import\n" + it) }
                                                ?: run { modelStatus = "Pilih source terlebih dahulu." }
                                        } else if (draft.startsWith("/repo-audit\n")) {
                                            draft = draft.replaceFirst("/repo-audit", "/knowledge-import")
                                            modelStatus = "Bundle siap diimpor sebagai knowledge terenkripsi saat dikirim."
                                        } else {
                                            modelStatus = "Pilih source terlebih dahulu untuk menyiapkan bundle knowledge."
                                        }
                                    }
                                )
                            }
                        }
                        if (modelStatus.isNotBlank()) {
                            Text(modelStatus, style = MaterialTheme.typography.bodySmall, maxLines = 3, overflow = TextOverflow.Ellipsis)
                        }
                        if (toolsOnly && preparedSourceBundle != null) {
                            Button(onClick = {
                                preparedSourceBundle?.let { returnToTerminal("/repo-audit\n" + it) }
                            }, modifier = Modifier.fillMaxWidth()) { Text("Audit source di Terminal") }
                        }
                        if (!toolsOnly) {
                        OutlinedTextField(
                            value = draft,
                            onValueChange = { draft = it.take(96_000) },
                            modifier = Modifier.fillMaxWidth(),
                            label = { Text("Pesan untuk DW lokal") },
                            enabled = !busy,
                            maxLines = 5
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = {
                                    val value = draft
                                    if (value.isNotBlank() && !busy) {
                                        val admission = runCatching { core.prepareSubmission() }
                                        if (admission.isFailure) {
                                            modelStatus = admission.exceptionOrNull()?.message
                                                ?: "DW Core masih menyelesaikan tugas sebelumnya."
                                        } else {
                                            submissionPrepared = true
                                            busy = true
                                            generating = true
                                            nativeTaskActive = true
                                            processingStage = "Menyiapkan"
                                            streamingText = ""
                                            draft = ""
                                            val pendingId = "pending-${SystemClock.elapsedRealtimeNanos()}"
                                            messages += CoreReply(pendingId, value, "Pesan diterima. Menyiapkan inferensi lokal…", "MENYIAPKAN")
                                            val submittedAt = SystemClock.elapsedRealtime()
                                            var firstTokenAt: Long? = null
                                            appendLog("MESSAGE_SENT chars=${value.length}")
                                            appendLog("UI_PENDING_MESSAGE_SHOWN")
                                            appendLog("SUBMISSION_PREPARED")
                                            scope.launch {
                                                submissionPrepared = false
                                                activeSubmission = true
                                                try {
                                                    processingStage = "Berpikir"
                                                    appendLog("TASK_DISPATCHED")
                                                    val reply = withContext(Dispatchers.IO) {
                                                        core.submit(
                                                            text = value,
                                                            onOutputDelta = { token ->
                                                                scope.launch(Dispatchers.Main.immediate) {
                                                                    if (firstTokenAt == null) {
                                                                        firstTokenAt = SystemClock.elapsedRealtime()
                                                                        processingStage = "Menghasilkan jawaban"
                                                                        appendLog("FIRST_TOKEN after_ms=${firstTokenAt!! - submittedAt}")
                                                                    }
                                                                    streamingText += token
                                                                }
                                                            },
                                                            onLifecycleEvent = { event ->
                                                                scope.launch(Dispatchers.Main.immediate) {
                                                                    appendLog(event)
                                                                    if (event.startsWith("TASK_STARTED")) processingStage = "DW Core menjalankan capability terpilih"
                                                                    if (event.startsWith("BRAIN_UNDERSTANDING")) processingStage = "DW Brain memahami maksud dan konteks"
                                                                    if (event.startsWith("TASK_COMPLETED") || event.startsWith("TASK_FAILED") || event.startsWith("TASK_CANCELLED")) processingStage = "Menyimpan hasil dan evidence"
                                                                }
                                                            }
                                                        )
                                                    }
                                                    messages.removeAll { it.taskId == pendingId }
                                                    messages += reply
                                                    appendLog("TASK_TERMINAL state=${reply.state} total_ms=${SystemClock.elapsedRealtime() - submittedAt}")
                                                    firstTokenAt?.let { appendLog("TOKEN_STREAM_MS=${SystemClock.elapsedRealtime() - it}") }
                                                } catch (cancelled: CancellationException) {
                                                    appendLog("COROUTINE_CANCELLED after_ms=${SystemClock.elapsedRealtime() - submittedAt}")
                                                    val refreshed = runCatching { withContext(Dispatchers.IO) { core.history() } }.getOrNull()
                                                    messages.removeAll { it.taskId == pendingId }
                                                    if (refreshed != null) {
                                                        messages.clear()
                                                        messages.addAll(refreshed)
                                                    } else {
                                                        messages += CoreReply(pendingId, value, "Eksekusi dibatalkan.", "CANCELLED")
                                                    }
                                                    modelStatus = "Eksekusi dibatalkan oleh lifecycle coroutine; periksa riwayat task untuk status terminal."
                                                } catch (error: Exception) {
                                                    appendLog("TASK_EXCEPTION type=${error::class.java.simpleName} after_ms=${SystemClock.elapsedRealtime() - submittedAt}")
                                                    val refreshed = runCatching { withContext(Dispatchers.IO) { core.history() } }.getOrNull()
                                                    messages.removeAll { it.taskId == pendingId }
                                                    if (refreshed != null) {
                                                        messages.clear()
                                                        messages.addAll(refreshed)
                                                    } else {
                                                        messages += CoreReply(pendingId, value, "Tugas gagal: ${error::class.java.simpleName}.", "FAILED")
                                                    }
                                                    modelStatus = error.message ?: "Permintaan gagal."
                                                } finally {
                                                    activeSubmission = false
                                                    submissionPrepared = false
                                                    generating = false
                                                    nativeTaskActive = false
                                                    processingStage = ""
                                                    streamingText = ""
                                                    busy = false
                                                    appendLog("UI_UNLOCKED")
                                                }
                                            }
                                        }
                                    }
                                },
                                enabled = draft.isNotBlank() && !busy && !nativeTaskActive
                            ) { Text(if (busy) "Memproses…" else "Kirim") }
                            if (generating) {
                                TextButton(
                                    onClick = {
                                        appendLog("CANCEL_REQUESTED_BY_OWNER")
                                        core.cancelGeneration()
                                        processingStage = "Menghentikan inferensi…"
                                    }
                                ) { Text("Hentikan") }
                            }
                        }
                        }
                    }
                    }
                    if (logDialogOpen) {
                        AlertDialog(
                            onDismissRequest = { logDialogOpen = false },
                            title = { Text("Log DW Core (lokal)") },
                            text = {
                                Text(
                                    if (logEntries.isEmpty()) "Belum ada aktivitas pada sesi ini."
                                    else logEntries.joinToString("\n"),
                                    style = MaterialTheme.typography.bodySmall,
                                    modifier = Modifier.verticalScroll(rememberScrollState())
                                )
                            },
                            confirmButton = {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = {
                                        copyText("DW Core - execution log", logEntries.joinToString("\n"))
                                    }, enabled = logEntries.isNotEmpty()) { Text("Salin semua") }
                                    Button(onClick = {
                                        logEntries.clear()
                                        appendLog("LOG_CLEARED")
                                    }) { Text("Bersihkan") }
                                    Button(onClick = { logDialogOpen = false }) { Text("Tutup") }
                                }
                            }
                        )
                    }
                    diagnosticsReport?.let { report ->
                        AlertDialog(
                            onDismissRequest = { diagnosticsReport = null },
                            title = { Text("Diagnostik DW Core") },
                            text = { Text(report, modifier = Modifier.verticalScroll(rememberScrollState())) },
                            confirmButton = {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Button(onClick = {
                                        copyText("DW Core - diagnostik lokal", report)
                                    }) { Text("Salin laporan") }
                                    Button(onClick = { diagnosticsReport = null }) { Text("Tutup") }
                                }
                            }
                        )
                    }
                }
            }
    }

    override fun onDestroy() {
        if (activeSubmission) {
            // Preserve cancellation if submit() has not yet consumed the reserved
            // submission slot. abortPreparedSubmission() here could clear the
            // reservation and let submit() reacquire the mutex while resetting cancel.
            boundCore?.cancelGeneration()
        } else if (submissionPrepared) {
            // No worker owns this reservation; release it so the bound service can close.
            boundCore?.abortPreparedSubmission()
        }
        if (serviceBound) {
            unbindService(serviceConnection)
            serviceBound = false
        }
        boundCore = null
        super.onDestroy()
    }
}
