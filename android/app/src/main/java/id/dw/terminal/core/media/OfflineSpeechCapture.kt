package id.dw.terminal.core.media

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import id.dw.terminal.core.policy.PhoneCoreGovernance

/**
 * Android on-device recognizer only. No network recognizer or cloud fallback is created.
 * API 31+ is required; availability depends on an installed on-device speech service/model.
 */
class OfflineSpeechCapture(
    context: Context,
    private val onReady: () -> Unit,
    private val onResult: (String) -> Unit,
    private val onFailure: (Int) -> Unit
) : RecognitionListener, AutoCloseable {
    private val appContext = context.applicationContext
    private var recognizer: SpeechRecognizer? = null
    private var closed = false

    fun start(languageTag: String = "id-ID") {
        check(!closed) { "Offline speech capture is closed." }
        PhoneCoreGovernance.requireAllowed("media.offline_asr", "transcribe_on_device")
        check(Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            "On-device speech recognition requires Android 12 or newer."
        }
        check(SpeechRecognizer.isOnDeviceRecognitionAvailable(appContext)) {
            "No on-device speech recognition service or language model is available."
        }
        val service = SpeechRecognizer.createOnDeviceSpeechRecognizer(appContext)
        recognizer = service
        service.setRecognitionListener(this)
        val request = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, languageTag)
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, false)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        service.startListening(request)
    }

    override fun onReadyForSpeech(params: Bundle?) = onReady()
    override fun onBeginningOfSpeech() = Unit
    override fun onRmsChanged(rmsdB: Float) = Unit
    override fun onBufferReceived(buffer: ByteArray?) = Unit
    override fun onEndOfSpeech() = Unit
    override fun onPartialResults(partialResults: Bundle?) = Unit
    override fun onEvent(eventType: Int, params: Bundle?) = Unit

    override fun onError(error: Int) {
        onFailure(error)
        close()
    }

    override fun onResults(results: Bundle?) {
        val candidates = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
        val transcript = candidates?.firstOrNull()?.trim().orEmpty()
        if (transcript.isBlank()) onFailure(SpeechRecognizer.ERROR_NO_MATCH) else onResult(transcript)
        close()
    }

    override fun close() {
        if (closed) return
        closed = true
        recognizer?.let { service ->
            runCatching {
                service.cancel()
                service.destroy()
            }
        }
        recognizer = null
    }
}
