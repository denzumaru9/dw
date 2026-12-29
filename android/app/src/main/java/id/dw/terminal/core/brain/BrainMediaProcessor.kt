package id.dw.terminal.core.brain

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Rect
import android.graphics.pdf.PdfRenderer
import android.media.MediaMetadataRetriever
import android.net.Uri
import android.os.ParcelFileDescriptor
import com.google.android.gms.tasks.Task
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.TextRecognizer
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.suspendCancellableCoroutine
import java.io.FileNotFoundException
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlin.math.max
import kotlin.math.min

/**
 * Offline, consent-by-explicit-picker media extraction.
 * Images, PDF pages and sampled video frames use bundled on-device OCR.
 * Audio is explicitly blocked until a local ASR model is integrated.
 */
class BrainMediaProcessor(context: Context) : AutoCloseable {
    data class Extraction(
        val name: String,
        val mimeType: String,
        val status: String,
        val text: String,
        val detail: String,
        val contentSha256: String? = null,
        val sourceProvenance: String = "explicit_document_picker"
    )

    private val appContext = context.applicationContext
    private val resolver = appContext.contentResolver
    private val recognizer: TextRecognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)

    suspend fun extract(uri: Uri, displayName: String): Extraction {
        val mime = resolver.getType(uri)?.lowercase().orEmpty()
        val size = runCatching {
            resolver.openFileDescriptor(uri, "r")?.use { it.statSize } ?: -1L
        }.getOrDefault(-1L)
        return when {
            mime.startsWith("image/") -> {
                require(size <= MAX_IMAGE_BYTES || size < 0) { "Image exceeds the 10 MB local processing limit." }
                val text = extractImage(uri)
                val digest = digestContent(uri, MAX_IMAGE_BYTES)
                Extraction(displayName, mime, "EXTRACTED_TEXT", text, "On-device OCR; no network or image upload.", digest)
            }
            mime == "application/pdf" -> {
                require(size <= MAX_DOCUMENT_BYTES || size < 0) { "PDF exceeds the 20 MB local processing limit." }
                val text = extractPdf(uri)
                val digest = digestContent(uri, MAX_DOCUMENT_BYTES)
                Extraction(displayName, mime, "EXTRACTED_TEXT", text, "PDF pages rendered locally and processed with bundled OCR.", digest)
            }
            mime.startsWith("video/") -> {
                require(size <= MAX_VIDEO_BYTES || size < 0) { "Video exceeds the 50 MB local processing limit." }
                val text = extractVideo(uri)
                val digest = digestContent(uri, MAX_VIDEO_BYTES)
                Extraction(displayName, mime, "EXTRACTED_FRAMES", text, "At most eight sampled frames processed locally with OCR.", digest)
            }
            mime.startsWith("audio/") -> {
                require(size <= MAX_AUDIO_BYTES || size < 0) { "Audio exceeds the 10 MB local metadata limit." }
                val digest = digestContent(uri, MAX_AUDIO_BYTES)
                Extraction(
                    displayName, mime, "PROCESSOR_UNAVAILABLE", "",
                    "Offline speech recognition is not integrated. DW will not send audio to a cloud transcription service.", digest
                )
            }
            else -> Extraction(displayName, mime, "UNSUPPORTED", "", "Supported media: images, PDF and video. Audio transcription is not available offline.")
        }
    }

    private fun digestContent(uri: Uri, maxBytes: Long): String {
        val digest = java.security.MessageDigest.getInstance("SHA-256")
        var total = 0L
        val stream = resolver.openInputStream(uri) ?: throw FileNotFoundException("Media content cannot be opened for digest.")
        stream.use { input ->
            val buffer = ByteArray(8192)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                total += count
                require(total <= maxBytes) { "Media exceeds its digest processing bound." }
                digest.update(buffer, 0, count)
            }
        }
        require(total > 0) { "Media content is empty." }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }

    private suspend fun extractImage(uri: Uri): String {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
            ?: throw FileNotFoundException("Image content cannot be opened.")
        require(bounds.outWidth > 0 && bounds.outHeight > 0) { "Image metadata is invalid." }
        require(bounds.outWidth.toLong() * bounds.outHeight.toLong() <= MAX_IMAGE_PIXELS) { "Image pixel count exceeds the local processing limit." }
        val sample = sampleSize(bounds.outWidth, bounds.outHeight)
        val bitmap = resolver.openInputStream(uri)?.use {
            BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
        } ?: throw FileNotFoundException("Image content cannot be decoded.")
        return bitmap.useBitmap { recognize(it) }
    }

    private suspend fun extractPdf(uri: Uri): String {
        val descriptor = resolver.openFileDescriptor(uri, "r")
            ?: throw FileNotFoundException("PDF content cannot be opened.")
        val renderer = PdfRenderer(descriptor)
        val output = StringBuilder()
        try {
            require(renderer.pageCount in 1..MAX_PDF_PAGES) { "PDF page count exceeds the 100-page local processing limit." }
            for (index in 0 until renderer.pageCount) {
                if (output.length >= MAX_EXTRACTED_CHARS) break
                val page = renderer.openPage(index)
                try {
                    val scale = min(1f, MAX_RENDER_DIMENSION.toFloat() / max(page.width, page.height).toFloat())
                    val width = max(1, (page.width * scale).toInt())
                    val height = max(1, (page.height * scale).toInt())
                    val bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888)
                    try {
                        page.render(bitmap, Rect(0, 0, width, height), null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                        val text = recognize(bitmap)
                        if (text.isNotBlank()) output.append("\n[PDF page ").append(index + 1).append("]\n").append(text).append('\n')
                    } finally {
                        bitmap.recycle()
                    }
                } finally {
                    page.close()
                }
            }
        } finally {
            renderer.close()
            descriptor.close()
        }
        return output.toString().take(MAX_EXTRACTED_CHARS)
    }

    private suspend fun extractVideo(uri: Uri): String {
        val retriever = MediaMetadataRetriever()
        val output = StringBuilder()
        try {
            retriever.setDataSource(appContext, uri)
            val durationMs = retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull()
                ?: throw IllegalArgumentException("Video duration metadata is unavailable.")
            require(durationMs > 0) { "Video duration is invalid." }
            val frameCount = (durationMs / 1000L).coerceIn(1L, MAX_VIDEO_FRAMES.toLong()).toInt()
            for (index in 0 until frameCount) {
                val positionMs = if (frameCount == 1) 0L else durationMs * index / frameCount
                val frame = retriever.getFrameAtTime(positionMs * 1000L, MediaMetadataRetriever.OPTION_CLOSEST_SYNC)
                    ?: continue
                val scaled = scaleBitmap(frame)
                if (scaled !== frame) frame.recycle()
                try {
                    val text = recognize(scaled)
                    if (text.isNotBlank()) output.append("\n[Video frame ").append(index + 1).append(" @ ").append(positionMs).append(" ms]\n").append(text).append('\n')
                } finally {
                    scaled.recycle()
                }
                if (output.length >= MAX_EXTRACTED_CHARS) break
            }
        } finally {
            retriever.release()
        }
        return output.toString().take(MAX_EXTRACTED_CHARS)
    }

    private suspend fun recognize(bitmap: Bitmap): String {
        if (bitmap.isRecycled) throw IllegalArgumentException("Media bitmap is no longer available.")
        val image = InputImage.fromBitmap(bitmap, 0)
        return recognizer.process(image).awaitResult().text.take(MAX_EXTRACTED_CHARS)
    }

    private fun sampleSize(width: Int, height: Int): Int {
        var sample = 1
        while ((width / sample).toLong() * (height / sample).toLong() > MAX_IMAGE_PIXELS / 4L) sample *= 2
        return sample
    }

    private fun scaleBitmap(bitmap: Bitmap): Bitmap {
        val maxDimension = max(bitmap.width, bitmap.height)
        if (maxDimension <= MAX_RENDER_DIMENSION) return bitmap
        val scale = MAX_RENDER_DIMENSION.toFloat() / maxDimension.toFloat()
        return Bitmap.createScaledBitmap(
            bitmap,
            max(1, (bitmap.width * scale).toInt()),
            max(1, (bitmap.height * scale).toInt()),
            true
        )
    }

    override fun close() {
        recognizer.close()
    }

    private inline fun <T> Bitmap.useBitmap(block: (Bitmap) -> T): T {
        try { return block(this) } finally { recycle() }
    }

    private suspend fun <T> Task<T>.awaitResult(): T = suspendCancellableCoroutine { continuation ->
        addOnSuccessListener { value -> if (continuation.isActive) continuation.resume(value) }
        addOnFailureListener { error -> if (continuation.isActive) continuation.resumeWithException(error) }
        addOnCanceledListener { if (continuation.isActive) continuation.cancel(CancellationException("Media OCR cancelled.")) }
    }

    companion object {
        private const val MAX_IMAGE_BYTES = 10L * 1024 * 1024
        private const val MAX_DOCUMENT_BYTES = 20L * 1024 * 1024
        private const val MAX_VIDEO_BYTES = 50L * 1024 * 1024
        private const val MAX_AUDIO_BYTES = 10L * 1024 * 1024
        private const val MAX_IMAGE_PIXELS = 20_000_000L
        private const val MAX_PDF_PAGES = 100
        private const val MAX_VIDEO_FRAMES = 8
        private const val MAX_RENDER_DIMENSION = 1600
        private const val MAX_EXTRACTED_CHARS = 100_000
    }
}
