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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import id.dw.terminal.core.CoreReply
import id.dw.terminal.core.DwCoreRuntime
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class OfflineCoreActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val core = DwCoreRuntime(this)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val messages = remember { mutableStateListOf<CoreReply>() }
                    val scope = rememberCoroutineScope()
                    var draft by remember { mutableStateOf("") }
                    var busy by remember { mutableStateOf(false) }

                    LaunchedEffect(Unit) {
                        val previous = withContext(Dispatchers.IO) { core.history() }
                        messages.addAll(previous)
                    }

                    Column(
                        Modifier.fillMaxSize().padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Text("DW Core Lokal", style = MaterialTheme.typography.headlineSmall)
                        Text("Mode offline · penyimpanan lokal")
                        Text(
                            "Core menjalankan perintah deterministik yang diizinkan. " +
                                "Model AI lokal belum terintegrasi; pesan bahasa alami disimpan sebagai NEEDS_MODEL."
                        )
                        LazyColumn(
                            Modifier.weight(1f),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            items(messages, key = { it.taskId }) { item ->
                                Text("Kamu: ${item.userText}")
                                Text("DW [${item.state}]: ${item.assistantText}")
                            }
                        }
                        OutlinedTextField(
                            value = draft,
                            onValueChange = { draft = it.take(4000) },
                            modifier = Modifier.fillMaxWidth(),
                            label = { Text("Pesan untuk Core lokal") },
                            enabled = !busy
                        )
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(
                                onClick = {
                                    val value = draft
                                    if (value.isNotBlank() && !busy) {
                                        busy = true
                                        draft = ""
                                        scope.launch {
                                            try {
                                                val reply = withContext(Dispatchers.IO) { core.submit(value) }
                                                messages += reply
                                            } finally {
                                                busy = false
                                            }
                                        }
                                    }
                                },
                                enabled = draft.isNotBlank() && !busy
                            ) { Text(if (busy) "Memproses…" else "Kirim") }
                            Button(onClick = { finish() }, enabled = !busy) { Text("Kembali") }
                        }
                    }
                }
            }
        }
    }
}
