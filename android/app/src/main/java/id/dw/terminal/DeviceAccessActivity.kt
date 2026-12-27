package id.dw.terminal

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.graphics.Bitmap
import java.io.File
import java.io.FileOutputStream
import android.os.Bundle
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
            var status by remember { mutableStateOf("Izin diminta hanya ketika fitur dipakai. Anda tetap dapat menolak.") }
            val cameraPermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestPermission()
            ) { granted -> { status = if (granted) "Izin kamera diberikan. Tekan tombol kamera sekali lagi untuk mengambil foto." else "Izin kamera ditolak." } }
            val microphonePermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestPermission()
            ) { granted -> status = if (granted) "Izin mikrofon diberikan." else "Izin mikrofon ditolak." }
            val locationPermission = rememberLauncherForActivityResult(
                ActivityResultContracts.RequestMultiplePermissions()
            ) { result -> status = if (result.values.any { it }) "Izin lokasi terbatas diberikan." else "Izin lokasi tidak diberikan." }
            val cameraCapture = rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()) { bitmap: Bitmap? ->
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
            val imagePicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri: Uri? ->
                status = uri?.let { "Media dipilih melalui pemilih Android. DW belum mengunggah atau membagikannya." } ?: "Pemilihan media dibatalkan."
            }
            val documentPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
                status = uri?.let { "Dokumen dipilih melalui Storage Access Framework. DW belum mengunggah atau membagikannya." } ?: "Pemilihan dokumen dibatalkan."
            }
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Column(
                    modifier = Modifier.fillMaxSize().padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Text("Akses perangkat DW", style = MaterialTheme.typography.headlineSmall)
                    Text("Akses kamera, mikrofon, dan lokasi diminta melalui dialog Android saat Anda menekan tombol. Foto, video, dan dokumen menggunakan pemilih sistem sehingga tidak memerlukan izin penyimpanan luas.")
                    Button(onClick = {
                        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
                            status = "Izin kamera sudah aktif."
                        } else cameraPermission.launch(Manifest.permission.CAMERA)
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan kamera") }
                    Button(onClick = {
                        if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                            status = "Izin mikrofon sudah aktif."
                        } else microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan mikrofon") }
                    Button(onClick = {
                        locationPermission.launch(arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.ACCESS_FINE_LOCATION))
                    }, modifier = Modifier.fillMaxWidth()) { Text("Izinkan lokasi saat diperlukan") }
                    Button(onClick = { imagePicker.launch("image/*") }, modifier = Modifier.fillMaxWidth()) { Text("Pilih foto") }
                    Button(onClick = { imagePicker.launch("video/*") }, modifier = Modifier.fillMaxWidth()) { Text("Pilih video") }
                    Button(onClick = { documentPicker.launch(arrayOf("application/pdf", "text/plain", "application/*")) }, modifier = Modifier.fillMaxWidth()) { Text("Pilih dokumen") }
                    Button(onClick = {
                        val share = Intent(Intent.ACTION_SEND).apply {
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TEXT, "Dibagikan ke aplikasi melalui DW.")
                        }
                        context.startActivity(Intent.createChooser(share, "Bagikan melalui aplikasi"))
                    }, modifier = Modifier.fillMaxWidth()) { Text("Buka aplikasi lain / bagikan teks") }
                    Text("Aplikasi lain dapat mengirim teks, gambar, video, dan PDF ke DW melalui menu Bagikan Android. DW tidak memperoleh akses membaca aplikasi lain secara menyeluruh.")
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
        val action = intent?.action
        val type = intent?.type.orEmpty()
        val text = intent?.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString().orEmpty()
        val uri = if (action == Intent.ACTION_SEND) {
            @Suppress("DEPRECATION")
            intent?.getParcelableExtra<Uri>(Intent.EXTRA_STREAM)
        } else null
        setContent {
            Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                Column(modifier = Modifier.fillMaxSize().padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("Konten diterima dari aplikasi lain", style = MaterialTheme.typography.headlineSmall)
                    Text("Jenis konten: $type")
                    if (text.isNotBlank()) Text("Teks: ${text.take(2000)}")
                    if (uri != null) Text("Lampiran diterima sebagai URI sementara. DW belum membaca atau menyimpan isi file.")
                    Text("Konten hanya diterima untuk ditinjau. Tidak ada tindakan otomatis atau pengiriman jaringan.")
                    Button(onClick = { finish() }) { Text("Tutup") }
                }
            }
        }
    }
}
