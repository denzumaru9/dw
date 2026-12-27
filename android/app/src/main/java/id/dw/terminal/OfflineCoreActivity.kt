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
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import id.dw.terminal.core.CoreReply
import id.dw.terminal.core.DwCoreRuntime

class OfflineCoreActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val core = DwCoreRuntime(this)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    val messages = remember { mutableStateListOf<CoreReply>().apply { addAll(core.history()) } }
                    var draft by remember { mutableStateOf("") }
                    Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text("DW Core Lokal", style = MaterialTheme.typography.headlineSmall)
                        Text("Mode offline · SQLite lokal · tanpa koneksi server")
                        Text("Fondasi Core deterministik. Model AI lokal belum terintegrasi; aplikasi tidak mengklaim kemampuan AI offline.")
                        LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            items(messages, key = { it.taskId }) { item ->
                                Text("Kamu: ${item.userText}")
                                Text("DW: ${item.assistantText}")
                            }
                        }
                        OutlinedTextField(value = draft, onValueChange = { draft = it },
                            modifier = Modifier.fillMaxWidth(), label = { Text("Pesan untuk Core lokal") })
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Button(onClick = {
                                val value = draft
                                if (value.isNotBlank()) { messages += core.submit(value); draft = "" }
                            }, enabled = draft.isNotBlank()) { Text("Kirim") }
                            Button(onClick = { finish() }) { Text("Kembali") }
                        }
                    }
                }
            }
        }
    }
}
