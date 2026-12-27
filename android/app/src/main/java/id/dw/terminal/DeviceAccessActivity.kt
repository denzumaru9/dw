package id.dw.terminal

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.Bundle
import android.os.Build
import java.io.File
import java.io.FileOutputStream
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat

class DeviceAccessActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            val context = LocalContext.current
            var status by remember { mutableStateOf("Akses hanya diminta setelah Anda memilih fitur.") }
            val cameraCapture = rememberLauncherForActivityResult(
                ActivityResultContracts.TakePicturePreview()
            ) { bitmap: Bitmap? ->
                if (bitmap == null) {
                    status = "Pengambilan foto dibatalkan."
                } else {
                    runCatching {
                        val photo = File(context.cacheDir, "dw-camera-${System.currentTimeMillis()}.jpg")
                        FileOutputStream(photo).use { output ->
                            check(bitmap.compress(Bitmap.CompressFormat.JPEG, 88, output)) { "Foto gagal disimpan." }
                        }
                        status = "Foto tersimpan sementara di penyimpanan privat DW (${photo.length()} byte). Belum dianalisis atau dikirim."
                    }.onFailure { status = it.message ?: "Foto gagal disimpan." }
                }
            }
            val cameraPermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestPermission()
            ) { granted ->
                status = if (granted) {
                    cameraCapture.launch(null)
                    "Izin kamera diberikan; kamera dibuka."
                } else "Izin kamera ditolak."
            }
            val microphonePermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestPermission()
            ) { granted ->
                status = if (granted) "Izin mikrofon diberikan. Fitur perekaman langsung belum diaktifkan." else "Izin mikrofon ditolak."
            }
            val locationPermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestMultiplePermissions()
            ) { result ->
                status = if (result.values.any { it }) "Izin lokasi terbatas diberikan." else "Izin lokasi tidak diberikan."
            }
            val notificationPermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestPermission()
            ) { granted ->
                status = if (granted) "Izin notifikasi diberikan." else "Izin notifikasi ditolak."
            }
            val imagePicker = rememberLauncherForActivityResult(
                ActivityResultContracts.GetContent()
            ) { uri: Uri? ->
                status = if (uri == null) "Pemilihan media dibatalkan." else "Media dipilih melalui pemilih Android. Pembacaan dan analisis media belum diaktifkan."
            }
            val documentPicker = rememberLauncherForActivityResult(
                ActivityResultContracts.OpenDocument()
            ) { uri: Uri? ->
                status = if (uri == null) "Pemilihan dokumen dibatalkan." else "Dokumen dipilih melalui Storage Access Framework. Impor isi dokumen ke Core belum diaktifkan."
            }
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Column(
                    modifier = Modifier.fillMaxSize().padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Text("Akses perangkat DW", style = MaterialTheme.typography.headlineSmall)
                    Text("DW meminta izin hanya saat fitur dipilih. Foto/video/dokumen menggunakan pemilih sistem; tidak perlu akses penyimpanan luas.")
                    Button(onClick = {
                        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                            cameraCapture.launch(null)
                        } else cameraPermission.launch(Manifest.permission.CAMERA)
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan kamera & ambil foto") }
                    Button(onClick = {
                        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                            status = "Izin mikrofon sudah aktif. Perekaman langsung belum diaktifkan."
                        } else microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan mikrofon") }
                    Button(onClick = {
                        locationPermission.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan lokasi saat diperlukan") }
                    Button(onClick = {
                        if (Build.VERSION.SDK_INT < 33) {
                            status = "Android versi ini tidak memerlukan izin notifikasi runtime."
                        } else if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) {
                            status = "Izin notifikasi sudah aktif."
                        } else notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan notifikasi") }
                    Button(onClick = { imagePicker.launch("image/*") }, modifier = Modifier.fillMaxWidth()) { Text("Pilih foto") }
                    Button(onClick = { imagePicker.launch("video/*") }, modifier = Modifier.fillMaxWidth()) { Text("Pilih video") }
                    Button(onClick = { documentPicker.launch(arrayOf("application/pdf", "text/plain", "application/*")) }, modifier = Modifier.fillMaxWidth()) { Text("Pilih dokumen") }
                    Button(onClick = {
                        val share = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TEXT, "Dibagikan melalui DW atas tindakan pengguna.")
                        }
                        context.startActivity(Intent.createChooser(share, "Bagikan melalui aplikasi"))
                    }, modifier = Modifier.fillMaxWidth()) { Text("Buka aplikasi lain / bagikan teks") }
                    Text("Aplikasi lain dapat mengirim teks, gambar, video, dan PDF ke DW melalui menu Bagikan Android. DW tidak mendapat akses membaca aplikasi lain secara menyeluruh.")
                    Text(status, style = MaterialTheme.typography.bodyMedium)
                    Button(onClick = { (context as? ComponentActivity)?.finish() }, modifier = Modifier.fillMaxWidth()) { Text("Kembali") }
                }
            }
        }
    }
}

class ShareReceiverActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val action = intent?.action.orEmpty()
        val type = intent?.type.orEmpty()
        val text = intent?.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString().orEmpty()
        val attachmentCount = when (action) {
            Intent.ACTION_SEND_MULTIPLE -> {
                @Suppress("DEPRECATION")
                intent?.getParcelableArrayListExtra<Uri>(Intent.EXTRA_STREAM)?.size ?: (intent?.clipData?.itemCount ?: 0)
            }
            Intent.ACTION_SEND -> {
                val stream = intent?.clipData?.itemCount ?: run {
                    @Suppress("DEPRECATION")
                    if (intent?.getParcelableExtra<Uri>(Intent.EXTRA_STREAM) != null) 1 else 0
                }
                stream
            }
            else -> 0
        }
        setContent {
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Column(
                    modifier = Modifier.fillMaxSize().padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Text("Konten diterima dari aplikasi lain", style = MaterialTheme.typography.headlineSmall)
                    Text("Jenis konten: ${type.ifBlank { "tidak diketahui" }}")
                    if (text.isNotBlank()) Text("Teks: ${text.take(2000)}")
                    if (attachmentCount > 0) Text("Lampiran diterima: $attachmentCount. File belum dibaca atau disalin.")
                    Text("Tidak ada tindakan otomatis atau pengiriman jaringan. Tinjau konten sebelum meneruskannya ke Core.")
                    Button(
                        onClick = {
                            val prompt = buildString {
                                if (text.isNotBlank()) append(text.take(3500))
                                if (attachmentCount > 0) {
                                    if (isNotBlank()) append("\n\n")
                                    append("Saya membagikan $attachmentCount lampiran bertipe ${type.ifBlank { "tidak diketahui" }} dari aplikasi lain. File belum dibaca atau diimpor. Tolong pandu langkah aman untuk menanganinya.")
                                }
                            }.take(4000)
                            startActivity(
                                Intent(this@ShareReceiverActivity, OfflineCoreActivity::class.java)
                                    .putExtra(Intent.EXTRA_TEXT, prompt)
                            )
                            finish()
                        },
                        enabled = text.isNotBlank() || attachmentCount > 0
                    ) { Text("Kirim konteks ke DW Core Lokal") }
                    Button(onClick = { finish() }) { Text("Tutup") }
                }
            }
        }
    }
}
