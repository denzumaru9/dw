package id.dw.terminal

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

private data class LocalChatMessage(val owner: Boolean, val text: String)

@Composable
internal fun LocalModelPanel(context: Context) {
    val scope = rememberCoroutineScope()
    val modelDirectory = remember(context) { File(context.filesDir, "models") }
    var modelFiles by remember { mutableStateOf(scanLocalModels(modelDirectory)) }
    var selectedModelName by rememberSaveable { mutableStateOf(LocalModelSelectionStore.load(context)?.takeIf { name -> modelFiles.any { it.name == name } } ?: modelFiles.firstOrNull()?.name.orEmpty()) }
    var engine by remember { mutableStateOf<LlamaCppLocalInferenceEngine?>(null) }
    var busy by remember { mutableStateOf(false) }
    var showChat by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("Model lokal belum dimuat. Tidak ada model yang diunduh otomatis.") }
    var modelFingerprint by remember { mutableStateOf<String?>(null) }
    val session = remember { LocalConversationSession() }
    val chatMessages = remember { mutableStateListOf<LocalChatMessage>() }

    DisposableEffect(engine) {
        onDispose { engine?.close() }
    }

    val importPicker = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument()
    ) { uri: Uri? ->
        if (uri != null) {
            scope.launch {
                busy = true
                status = "Mengimpor model ke penyimpanan privat…"
                try {
                    val imported = withContext(Dispatchers.IO) {
                        val name = context.contentResolver.query(
                            uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null
                        )?.use { cursor ->
                            if (cursor.moveToFirst()) cursor.getString(0) else null
                        } ?: uri.lastPathSegment.orEmpty()
                        val input = context.contentResolver.openInputStream(uri)
                            ?: throw IllegalStateException("File model tidak dapat dibuka.")
                        input.use {
                            val file = LocalModelImporter.importModel(it, name, modelDirectory)
                            file to LocalModelFingerprint.sha256(file)
                        }
                    }
                    modelFiles = scanLocalModels(modelDirectory)
                    selectedModelName = imported.first.name
                    LocalModelSelectionStore.save(context, imported.first.name)
                    modelFingerprint = imported.second
                    session.clear()
                    chatMessages.clear()
                    status = "Model tersimpan secara privat: ${imported.first.name}. SHA-256 tersedia di bawah. Muat secara manual untuk memulai inferensi."
                } catch (error: Exception) {
                    status = error.message ?: "Impor model gagal."
                } finally {
                    busy = false
                }
            }
        }
    }

    Surface(
        modifier = Modifier.fillMaxWidth(),
        color = Color(0xFF071008),
        shape = RoundedCornerShape(10.dp)
    ) {
        Column(
            modifier = Modifier.fillMaxWidth().padding(10.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text("INFERENSI LOKAL", style = MaterialTheme.typography.labelLarge)
            Text(status, style = MaterialTheme.typography.bodySmall)
            modelFingerprint?.let { digest ->
                SelectionContainer {
                    Text("SHA-256: $digest", style = MaterialTheme.typography.labelSmall)
                }
            }
            if (modelFiles.isEmpty()) {
                Text("Belum ada file GGUF di penyimpanan privat.", style = MaterialTheme.typography.bodySmall)
            } else {
                modelFiles.forEach { file ->
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(
                            text = "${file.name} · ${file.length() / (1024 * 1024)} MB",
                            modifier = Modifier.weight(1f),
                            style = MaterialTheme.typography.bodySmall
                        )
                        Button(
                            enabled = !busy && engine == null,
                            onClick = {
                                if (selectedModelName != file.name) {
                                    session.clear()
                                    chatMessages.clear()
                                    modelFingerprint = null
                                }
                                selectedModelName = file.name
                                    LocalModelSelectionStore.save(context, file.name)
                            }
                        ) { Text(if (selectedModelName == file.name) "Dipilih" else "Pilih") }
                    }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(
                    enabled = !busy && engine == null,
                    onClick = { importPicker.launch(arrayOf("*/*")) }
                ) { Text("Impor GGUF") }
                Button(
                    enabled = !busy && engine == null &&
                        modelFiles.any { it.name == selectedModelName },
                    onClick = {
                        scope.launch {
                            busy = true
                            status = "Memuat model lokal ke memori perangkat…"
                            val candidate = LlamaCppLocalInferenceEngine(context)
                            try {
                                val digest = withContext(Dispatchers.IO) {
                                    val selectedFile = File(modelDirectory, selectedModelName)
                                    val sha256 = LocalModelFingerprint.sha256(selectedFile)
                                    candidate.loadModel(selectedFile)
                                    sha256
                                }
                                engine = candidate
                                modelFingerprint = digest
                                status = "Model dimuat · inferensi berlangsung lokal di perangkat."
                            } catch (error: Exception) {
                                candidate.close()
                                status = error.message ?: "Model tidak dapat dimuat pada perangkat ini."
                            } finally {
                                busy = false
                            }
                        }
                    }
                ) { Text("Muat") }
                Button(
                    enabled = !busy && engine != null,
                    onClick = {
                        engine?.close()
                        engine = null
                        showChat = false
                        session.clear()
                        chatMessages.clear()
                        status = "Model dilepas dari memori perangkat."
                    }
                ) { Text("Lepas") }
            }
            Button(
                enabled = engine != null && !busy,
                onClick = { showChat = true },
                modifier = Modifier.fillMaxWidth()
            ) { Text("Percakapan Lokal") }
        }
    }

    if (showChat && engine != null) {
        LocalConversationDialog(
            engine = engine!!,
            session = session,
            messages = chatMessages,
            onDismiss = { showChat = false }
        )
    }
}

@Composable
private fun LocalConversationDialog(
    engine: LocalInferenceEngine,
    session: LocalConversationSession,
    messages: MutableList<LocalChatMessage>,
    onDismiss: () -> Unit
) {
    val scope = rememberCoroutineScope()
    var draft by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("Riwayat percakapan ini hanya disimpan sementara selama sesi dialog.") }

    AlertDialog(
        onDismissRequest = { if (!busy) onDismiss() },
        title = { Text("Percakapan Lokal DW") },
        text = {
            Column(
                modifier = Modifier.fillMaxWidth().heightIn(min = 260.dp, max = 520.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(status, style = MaterialTheme.typography.bodySmall)
                LazyColumn(
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    items(messages) { message ->
                        Surface(
                            color = if (message.owner) Color(0xFF102015) else Color(0xFF0A160D),
                            shape = RoundedCornerShape(8.dp)
                        ) {
                            Column(Modifier.fillMaxWidth().padding(8.dp)) {
                                Text(if (message.owner) "Pemilik" else "DW Lokal")
                                Text(message.text)
                            }
                        }
                    }
                }
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("Pesan lokal") },
                    minLines = 2,
                    enabled = !busy
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        enabled = !busy && draft.isNotBlank(),
                        onClick = {
                            val current = draft
                            draft = ""
                            appendLocalOwnerMessage(messages, current)
                            busy = true
                            status = "DW sedang memproses secara lokal…"
                            scope.launch {
                                try {
                                    val answer = session.reply(engine, current)
                                    messages.add(LocalChatMessage(false, answer))
                                    status = "Selesai · tidak menggunakan jaringan atau layanan AI eksternal."
                                } catch (error: Exception) {
                                    messages.removeLastOrNull()
                                    draft = current
                                    status = error.message ?: "Inferensi lokal gagal."
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    ) { Text("Kirim") }
                    Button(
                        enabled = !busy && draft.isNotBlank(),
                        onClick = {
                            val current = draft
                            draft = ""
                            appendLocalOwnerMessage(messages, current)
                            busy = true
                            status = "DW sedang menyusun objek JSON lokal…"
                            scope.launch {
                                try {
                                    val answer = session.replyStructured(engine, current)
                                    messages.add(LocalChatMessage(false, answer))
                                    status = "Objek JSON valid dihasilkan secara lokal."
                                } catch (error: Exception) {
                                    messages.removeLastOrNull()
                                    draft = current
                                    status = error.message ?: "Structured inference gagal."
                                } finally {
                                    busy = false
                                }
                            }
                        }
                    ) { Text("JSON") }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        enabled = busy,
                        onClick = { engine.cancel() }
                    ) { Text("Batal") }
                    Button(
                        enabled = !busy,
                        onClick = {
                            session.clear()
                            messages.clear()
                            status = "Riwayat percakapan lokal dibersihkan."
                        }
                    ) { Text("Bersihkan") }
                }
            }
        },
        confirmButton = {
            Button(enabled = !busy, onClick = onDismiss) { Text("Tutup") }
        },
        containerColor = Color(0xFF050805)
    )
}

private fun appendLocalOwnerMessage(messages: MutableList<LocalChatMessage>, text: String) {
    // Keep the visible transcript bounded even if the owner chats for a long session.
    while (messages.size > 14) messages.removeAt(0)
    messages.add(LocalChatMessage(true, text))
}

private fun scanLocalModels(directory: File): List<File> {
    if (!directory.exists() && !directory.mkdirs()) return emptyList()
    return directory.listFiles()
        .orEmpty()
        .filter { file ->
            try {
                LocalModelFilePolicy.validate(file, directory)
                true
            } catch (_: Exception) {
                false
            }
        }
        .sortedBy { it.name.lowercase() }
}
