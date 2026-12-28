package id.dw.terminal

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
import id.dw.terminal.core.inference.LocalModelInfo
import id.dw.terminal.core.inference.LocalModelManager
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
                MaterialTheme {
                    Surface(modifier = Modifier.fillMaxSize()) {
                        Column(
                            modifier = Modifier.fillMaxSize().padding(24.dp),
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
                CoreServiceState.Starting -> MaterialTheme {
                    Surface(modifier = Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
                            Text("Memulai DW Core lokal…")
                            Text("Inisialisasi hanya berjalan di perangkat; gateway tidak diperlukan.")
                        }
                    }
                }
                is CoreServiceState.Ready -> CoreContent(state.runtime)
                is CoreServiceState.Failed -> MaterialTheme {
                    Surface(modifier = Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxSize().padding(24.dp), verticalArrangement = Arrangement.Center) {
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
        val modelManager = LocalModelManager(this)
            MaterialTheme {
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
                    var modelInfo by remember { mutableStateOf<LocalModelInfo?>(null) }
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
                    fun copyText(label: String, value: String) {
                        clipboard.setPrimaryClip(ClipData.newPlainText(label, value))
                        appendLog("CLIPBOARD_COPY source=$label chars=${value.length}")
                    }
                    var modelStatus by remember { mutableStateOf("DW Core Brain aktif tanpa model. Adapter generatif lokal opsional: impor Qwen2.5 0.5B Instruct GGUF jika ingin mengaktifkannya. APK tidak menyertakan file model.") }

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
                                        "[${it.name} · ${it.status}]\n${it.text}"
                                    }.take(3_300)
                                    if (text.isNotBlank()) {
                                        draft = "/summarize-and-actions\n$text"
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
                                    draft = "/repo-audit\n" + bundle
                                    modelStatus = "Source siap diaudit · ${uris.size} file · lokal · tidak dieksekusi."
                                } catch (error: Exception) {
                                    modelStatus = error.message ?: "Impor source gagal dengan aman."
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    }

                    val modelPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
                        if (uri != null && !busy && !nativeTaskActive) {
                            busy = true
                            scope.launch {
                                try {
                                    val info = withContext(Dispatchers.IO) {
                                        modelManager.importAndPreflight(uri)
                                    }
                                    modelInfo = info
                                    modelStatus = if (info.preflight.accepted) {
                                        "GGUF staging siap · SHA-256 ${info.sha256.take(16)}… · model lama tetap aman sampai validasi native berhasil."
                                    } else {
                                        "GGUF ditolak preflight: ${info.preflight.reason}"
                                    }
                                } catch (error: Exception) {
                                    modelStatus = error.message ?: "Impor model gagal."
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
                                appendLog("UI_WATCHDOG timeout_ms=185000 action=cancel_native")
                                processingStage = "Batas waktu terlampaui · native diminta berhenti; UI tetap dapat digunakan"
                                modelStatus = "Inferensi melewati batas waktu. DW sedang menghentikan pemanggilan native; pengiriman baru dan operasi model ditahan sampai aman."
                                busy = false
                                core.cancelGeneration()
                            }
                        }
                    }

                    LaunchedEffect(Unit) {
                        runCatching {
                            val previous = withContext(Dispatchers.IO) { core.history() }
                            messages.addAll(previous)
                            val savedModel = withContext(Dispatchers.IO) { modelManager.existingModel() }
                            if (savedModel != null) {
                                modelInfo = savedModel
                                modelStatus = if (savedModel.preflight.accepted) {
                                    "Model tersedia · SHA-256 ${savedModel.sha256.take(16)}… · siap dimuat."
                                } else {
                                    "Model ditemukan tetapi preflight gagal: ${savedModel.preflight.reason}"
                                }
                            }
                        }.onFailure { error ->
                            // Keystore/database corruption must fail closed without crashing
                            // the Core screen or exposing plaintext fallback behavior.
                            modelStatus = "Core belum dapat memulihkan riwayat atau model: ${error::class.java.simpleName}. Data terenkripsi tetap terkunci."
                        }
                    }

                    ModalNavigationDrawer(
                        drawerState = drawerState,
                        drawerContent = {
                            ModalDrawerSheet {
                                Column(
                                    Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(12.dp)
                                ) {
                                    Text("Menu DW Core", style = MaterialTheme.typography.titleLarge)
                                    Text("Kontrol perangkat, model, dan diagnostik", style = MaterialTheme.typography.bodySmall)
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
                                                    appendLine("Native llama.cpp library: ${if (coreState.nativeRuntimeAvailable) "available" else "unavailable"}")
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
                        Text("Mode offline · Brain deterministik lokal · tanpa fallback jaringan")
                        Text("Core Brain: ACTIVE · Adapter model generatif opsional: ${if (core.isModelLoaded) "LOADED" else "NOT_LOADED"}")
                        Text("Memori lokal terenkripsi: /remember <catatan> · /recall <kata kunci>")
                        Text("Brain: percakapan, domain knowledge, diagnosis, coding proposal dengan Qwen opsional, source review, repository/architecture audit, SQL migration review, code extraction, serta OCR lokal gambar/PDF/video. Transkripsi audio offline belum tersedia.")
                        Text("Operasi HIGH/CRITICAL belum diaktifkan dan selalu ditolak; tidak ada persetujuan otomatis.", style = MaterialTheme.typography.bodySmall)
                        Text(
                            "Adapter generatif hanya dijalankan setelah dipilih dan dimuat. Batas awal: satu sesi, " +
                                "context 2048 token, output maksimum 128 token."
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = { modelPicker.launch(arrayOf("*/*")) }, enabled = !busy && !nativeTaskActive && !core.isModelLoaded) {
                                Text("Impor GGUF")
                            }
                            Button(
                                onClick = {
                                    val info = modelInfo
                                    if (info != null && info.preflight.accepted && !busy) {
                                        busy = true
                                        scope.launch {
                                            try {
                                                withContext(Dispatchers.IO) { core.loadModel(info) }
                                                val committedInfo = if (info.staged) {
                                                    withContext(Dispatchers.IO) { modelManager.commitStagedModel(info) }
                                                } else info
                                                modelInfo = committedInfo
                                                modelStatus = "Model aktif di memori · ${committedInfo.sha256.take(16)}…"
                                            } catch (error: Exception) {
                                                if (info.staged) {
                                                    runCatching { withContext(Dispatchers.IO) { core.unloadModel() } }
                                                    val restoredModel = runCatching {
                                                        withContext(Dispatchers.IO) {
                                                            modelManager.discardStagedModel(info)
                                                            modelManager.existingModel()
                                                        }
                                                    }.getOrNull()
                                                    modelInfo = restoredModel
                                                }
                                                modelStatus = error.message ?: "Model gagal dimuat; model tersimpan sebelumnya dipertahankan."
                                            } finally {
                                                busy = false
                                            }
                                        }
                                    }
                                },
                                enabled = !busy && !nativeTaskActive && modelInfo?.preflight?.accepted == true && !core.isModelLoaded
                            ) { Text("Muat model") }
                            Button(
                                onClick = {
                                    busy = true
                                    scope.launch {
                                        try {
                                            withContext(Dispatchers.IO) { core.unloadModel() }
                                            modelStatus = "Model dilepas dari memori."
                                        } catch (error: Exception) {
                                            modelStatus = error.message ?: "Model gagal dilepas dengan aman."
                                        } finally {
                                            busy = false
                                        }
                                    }
                                },
                                enabled = !busy && !nativeTaskActive && core.isModelLoaded
                            ) { Text("Lepas") }
                        }
                        Text(modelStatus, style = MaterialTheme.typography.bodySmall)

                                    Button(onClick = { logDialogOpen = true }, modifier = Modifier.fillMaxWidth()) {
                                        Text("Log aktivitas (${logEntries.size})")
                                    }
                                }
                            }
                        }
                    ) {
                    Column(
                        Modifier.fillMaxSize().padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalAlignment = androidx.compose.ui.Alignment.CenterVertically
                        ) {
                            Button(onClick = { scope.launch { drawerState.open() } }) { Text("☰") }
                            Column(Modifier.weight(1f)) {
                                Text("DW Core", style = MaterialTheme.typography.titleLarge)
                                Text(
                                    if (core.isModelLoaded) "Offline · Core Brain aktif" else "Offline · Core Brain aktif · model opsional",
                                    style = MaterialTheme.typography.bodySmall
                                )
                            }
                        }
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
                                        Button(onClick = {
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
                                                    Button(onClick = {
                                                        copyText("DW Core - jawaban", item.assistantText)
                                                    }) { Text("Salin jawaban") }
                                                    Button(onClick = {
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
                        if (generating) {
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
                        Button(
                            onClick = { mediaPicker.launch(arrayOf("image/*", "application/pdf", "video/*", "audio/*")) },
                            enabled = !busy && !nativeTaskActive
                        ) { Text("Analisis media lokal (OCR)") }
                        Button(
                            onClick = { sourcePicker.launch(arrayOf("text/*", "application/octet-stream")) },
                            enabled = !busy && !nativeTaskActive
                        ) { Text("Pilih source untuk audit") }
                        Button(
                            onClick = {
                                if (draft.startsWith("/repo-audit\\n")) {
                                    draft = draft.replaceFirst("/repo-audit", "/knowledge-import")
                                    modelStatus = "Bundle siap diimpor sebagai knowledge terenkripsi saat dikirim."
                                } else {
                                    modelStatus = "Pilih source terlebih dahulu untuk menyiapkan bundle knowledge."
                                }
                            },
                            enabled = !busy && !nativeTaskActive
                        ) { Text("Jadikan knowledge lokal") }
                        OutlinedTextField(
                            value = draft,
                            onValueChange = { draft = it.take(96_000) },
                            modifier = Modifier.fillMaxWidth(),
                            label = { Text("Pesan untuk DW lokal") },
                            enabled = !busy
                        )
                        Text("Pesan percakapan dibatasi 3.400 karakter. Bundle audit source dibatasi 96.000 karakter; gunakan format === FILE: relative/path === sebelum setiap source file.")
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
                                                                    if (event.startsWith("BRAIN_UNDERSTANDING")) processingStage = "DW Core memahami maksud dan konteks"
                                                                    if (event == "INFERENCE_PROMPT_BUILD_START") processingStage = "Menyiapkan konteks percakapan"
                                                                    if (event.startsWith("INFERENCE_PROMPT_READY")) processingStage = "Mengirim prompt ke Qwen lokal"
                                                                    if (event == "JNI_GENERATION_START" || event == "JNI_CALL_ENTERING") processingStage = "Qwen sedang memproses prompt"
                                                                    if (event == "NATIVE_FIRST_TOKEN") processingStage = "Menghasilkan jawaban"
                                                                    if (event.startsWith("JNI_GENERATION_COMPLETE") || event.startsWith("JNI_CALL_RETURNED")) processingStage = "Menyimpan hasil"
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
                            Button(
                                onClick = {
                                    appendLog("CANCEL_REQUESTED_BY_OWNER")
                                    core.cancelGeneration()
                                    processingStage = "Menghentikan inferensi…"
                                },
                                enabled = generating
                            ) { Text("Hentikan") }
                            Button(onClick = {
                                if (generating) {
                                    appendLog("LEAVE_SCREEN_CANCEL_REQUESTED")
                                    core.cancelGeneration()
                                }
                                finish()
                            }) { Text("Kembali") }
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
                                    style = MaterialTheme.typography.bodySmall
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
                            text = { Text(report) },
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
