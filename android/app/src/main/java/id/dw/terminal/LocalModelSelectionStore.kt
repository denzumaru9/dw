package id.dw.terminal

import android.content.Context
import java.io.File

/**
 * Persists only the selected GGUF filename, never an arbitrary filesystem path.
 * The runner resolves it beneath the app-private files/models directory.
 */
internal object LocalModelSelectionStore {
    private const val PREFERENCES = "dw_local_model_selection_v1"
    private const val SELECTED_MODEL = "selected_model_name"

    fun save(context: Context, fileName: String) {
        require(isSafeModelFileName(fileName)) { "Nama file model tidak valid." }
        check(
            context.applicationContext
                .getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
                .edit()
                .putString(SELECTED_MODEL, fileName)
                .commit()
        ) { "Pilihan model lokal gagal disimpan." }
    }

    fun load(context: Context): String? {
        val name = context.applicationContext
            .getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
            .getString(SELECTED_MODEL, null)
            ?: return null
        return name.takeIf(::isSafeModelFileName)
    }

    fun resolveSelected(context: Context, modelDirectory: File): File? {
        val name = load(context) ?: return null
        val directory = modelDirectory.canonicalFile
        val candidate = File(directory, name)
        return runCatching { LocalModelFilePolicy.validate(candidate, directory) }.getOrNull()
    }

    internal fun isSafeModelFileName(value: String): Boolean =
        value.length in 5..255 &&
            value.endsWith(".gguf", ignoreCase = true) &&
            value != "." && value != ".." &&
            value.none { it == '/' || it == '\\\\' || it.isISOControl() } &&
            File(value).name == value
}
