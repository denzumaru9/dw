package id.dw.terminal

import android.content.Context
import android.content.Intent
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import androidx.core.content.pm.PackageInfoCompat
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.ByteArrayOutputStream
import java.io.FileOutputStream
import java.io.IOException
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.net.URI
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

data class DownloadedUpdate(
    val versionCode: Int,
    val versionName: String,
    val releaseNotes: String,
    val apkFile: File
)

sealed class UpdateCheckResult {
    data object NoRelease : UpdateCheckResult()
    data object UpToDate : UpdateCheckResult()
    data class Downloaded(val update: DownloadedUpdate) : UpdateCheckResult()
}

/**
 * Explicit, owner-triggered updater backed only by published GitHub Releases.
 *
 * Android still presents its own package-installer confirmation. This app never
 * silently installs packages and never downloads workflow artifacts.
 */
class UpdateManager(context: Context) {
    private val appContext = context.applicationContext
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(60, TimeUnit.SECONDS)
        .callTimeout(3, TimeUnit.MINUTES)
        .followRedirects(true)
        .addNetworkInterceptor { chain ->
            val url = chain.request().url
            if (!url.isHttps || url.port != 443 || url.host !in TRUSTED_DOWNLOAD_HOSTS) {
                throw IOException("DW update URL is outside the trusted HTTPS hosts.")
            }
            chain.proceed(chain.request())
        }
        .build()

    fun checkAndDownload(): UpdateCheckResult {
        if (appContext.packageName != APPLICATION_ID) {
            throw IOException("Pembaruan resmi hanya tersedia untuk paket rilis DW, bukan build debug.")
        }

        val release = findLatestRelease() ?: return UpdateCheckResult.NoRelease
        val installedPackage = appContext.packageManager.getPackageInfo(appContext.packageName, 0)
        val installedVersion = PackageInfoCompat.getLongVersionCode(installedPackage)
        if (release.versionCode.toLong() <= installedVersion) return UpdateCheckResult.UpToDate
        if (release.minSdk > Build.VERSION.SDK_INT) {
            throw IOException("Pembaruan membutuhkan Android API ${release.minSdk} atau lebih baru.")
        }

        val apk = downloadAndVerify(release)
        try {
            verifyInstalledSignerAndVersion(apk, release.versionCode, release.versionName)
        } catch (error: Exception) {
            apk.delete()
            throw error
        }
        return UpdateCheckResult.Downloaded(
            DownloadedUpdate(
                versionCode = release.versionCode,
                versionName = release.versionName,
                releaseNotes = release.releaseNotes,
                apkFile = apk
            )
        )
    }

    fun installIntent(update: DownloadedUpdate): Intent {
        if (appContext.packageName != APPLICATION_ID) {
            throw IOException("Build ini tidak dapat memasang pembaruan paket rilis.")
        }
        val directory = File(appContext.cacheDir, UPDATE_DIRECTORY).canonicalFile
        val apk = update.apkFile.canonicalFile
        if (apk.parentFile != directory || !apk.isFile || apk.length() <= 0L || apk.isSymbolicLink()) {
            throw IOException("File pembaruan tidak valid atau tidak berada di cache DW.")
        }
        verifyInstalledSignerAndVersion(apk, update.versionCode, update.versionName)
        val uri = FileProvider.getUriForFile(
            appContext,
            "${appContext.packageName}.fileprovider",
            apk
        )
        return Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, APK_MIME_TYPE)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
    }

    fun unknownSourcesSettingsIntent(): Intent =
        Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${appContext.packageName}"))

    fun canInstallPackages(): Boolean =
        Build.VERSION.SDK_INT < Build.VERSION_CODES.O || appContext.packageManager.canRequestPackageInstalls()

    /**
     * Hash verification alone is not publisher authentication. Require the APK package,
     * version, and signing certificate set to match the installed DW application.
     */
    @Suppress("DEPRECATION")
    private fun verifyInstalledSignerAndVersion(apk: File, expectedVersionCode: Int, expectedVersionName: String) {
        val flags = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else {
            PackageManager.GET_SIGNATURES
        }
        val archive = appContext.packageManager.getPackageArchiveInfo(apk.absolutePath, flags)
            ?: throw IOException("APK tidak dapat dibaca untuk verifikasi identitas.")
        if (archive.packageName != APPLICATION_ID) throw IOException("Identitas paket APK pembaruan tidak cocok.")
        val archiveMinSdk = archive.applicationInfo?.minSdkVersion ?: -1
        if (!isCompatibleMinSdk(archiveMinSdk, Build.VERSION.SDK_INT)) throw IOException("APK tidak kompatibel dengan Android perangkat ini.")
        val archiveVersion = PackageInfoCompat.getLongVersionCode(archive)
        if (archiveVersion != expectedVersionCode.toLong()) throw IOException("VersionCode APK tidak cocok dengan manifest rilis.")
        if (archive.versionName != expectedVersionName) throw IOException("VersionName APK tidak cocok dengan manifest rilis.")
        val installed = appContext.packageManager.getPackageInfo(appContext.packageName, flags)
        val archiveSigners = signerDigests(archive)
        val installedSigners = signerDigests(installed)
        if (!sameSigningCertificateSet(archiveSigners, installedSigners)) {
            throw IOException("Sertifikat penanda tangan APK berbeda dari aplikasi DW terpasang.")
        }
    }

    @Suppress("DEPRECATION")
    private fun signerDigests(info: PackageInfo): Set<String> {
        val signatures = if (Build.VERSION.SDK_INT >= 28) {
            info.signingInfo?.apkContentsSigners?.toList().orEmpty()
        } else {
            info.signatures?.toList().orEmpty()
        }
        return signatures.map { signature ->
            MessageDigest.getInstance("SHA-256").digest(signature.toByteArray())
                .joinToString("") { "%02x".format(it.toInt() and 0xff) }
        }.toSet()
    }

    private fun findLatestRelease(): ReleaseManifest? {
        val releaseJson = getText(LATEST_RELEASE_URL, MAX_RELEASE_JSON_BYTES)
        if (releaseJson.isBlank()) return null
        val release = JSONObject(releaseJson)
        if (release.optBoolean("draft", true) || release.optBoolean("prerelease", true)) return null

        val assets = release.optJSONArray("assets") ?: JSONArray()
        val manifestAsset = assets.findAsset(UPDATE_MANIFEST_ASSET)
            ?: return null
        if (manifestAsset.size !in 1..MAX_MANIFEST_BYTES.toLong()) {
            throw IOException("Ukuran manifest pembaruan tidak valid.")
        }
        val manifest = JSONObject(getText(manifestAsset.url, MAX_MANIFEST_BYTES))
        if (manifest.optInt("schema", -1) != 1) throw IOException("Schema manifest pembaruan tidak didukung.")

        val applicationId = manifest.optString("applicationId")
        val versionCode = manifest.optInt("versionCode", -1)
        val versionName = manifest.optString("versionName")
        val apkName = manifest.optString("apkAsset")
        val sha256 = manifest.optString("sha256").lowercase()
        val minSdk = manifest.optInt("minSdk", -1)
        val notes = manifest.optString("releaseNotes").take(MAX_RELEASE_NOTES_CHARS)

        if (applicationId != APPLICATION_ID || versionCode <= 0 ||
            versionName.isBlank() || versionName.length > 40 ||
            !isSafeApkAssetName(apkName) || !SHA256_PATTERN.matches(sha256) ||
            minSdk < 26 || minSdk > 100
        ) {
            throw IOException("Manifest pembaruan tidak memenuhi kontrak DW.")
        }

        val apkAsset = assets.findAsset(apkName)
            ?: throw IOException("APK untuk versi terbaru tidak ditemukan pada GitHub Release.")
        if (apkAsset.size !in 1..MAX_APK_BYTES) throw IOException("Ukuran APK pembaruan di luar batas.")
        if (!isTrustedDownloadUrl(apkAsset.url)) throw IOException("URL APK bukan URL GitHub HTTPS yang diizinkan.")

        return ReleaseManifest(
            versionCode = versionCode,
            versionName = versionName,
            releaseNotes = notes,
            apkName = apkName,
            apkUrl = apkAsset.url,
            apkSize = apkAsset.size,
            sha256 = sha256,
            minSdk = minSdk
        )
    }

    private fun downloadAndVerify(release: ReleaseManifest): File {
        val directory = File(appContext.cacheDir, UPDATE_DIRECTORY)
        if (!directory.exists() && !directory.mkdirs()) throw IOException("Direktori cache pembaruan tidak dapat dibuat.")
        if (!directory.isDirectory || directory.isSymbolicLink()) throw IOException("Direktori cache pembaruan tidak aman.")

        val request = Request.Builder().url(release.apkUrl).get().build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw IOException("Unduhan pembaruan gagal (HTTP ${response.code}).")
            val body = response.body ?: throw IOException("Respons unduhan kosong.")
            if (body.contentLength() >= 0 && body.contentLength() != release.apkSize) {
                throw IOException("Ukuran APK tidak cocok dengan manifest.")
            }

            val temporary = File.createTempFile("dw-update-", ".part", directory)
            try {
                val digest = MessageDigest.getInstance("SHA-256")
                var total = 0L
                body.byteStream().use { input ->
                    FileOutputStream(temporary).use { output ->
                        val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            if (total > MAX_APK_BYTES || total > release.apkSize) {
                                throw IOException("Unduhan APK melewati batas ukuran.")
                            }
                            digest.update(buffer, 0, count)
                            output.write(buffer, 0, count)
                        }
                        output.fd.sync()
                    }
                }
                if (total != release.apkSize || hexDigest(digest.digest()) != release.sha256) {
                    throw IOException("Verifikasi SHA-256 APK gagal; file ditolak.")
                }

                val target = File(directory, "dw-update-${release.versionCode}.apk")
                if (Files.isSymbolicLink(target.toPath())) {
                    throw IOException("Target cache pembaruan tidak boleh berupa symbolic link.")
                }
                try {
                    Files.move(
                        temporary.toPath(),
                        target.toPath(),
                        StandardCopyOption.ATOMIC_MOVE,
                        StandardCopyOption.REPLACE_EXISTING
                    )
                } catch (_: AtomicMoveNotSupportedException) {
                    Files.move(temporary.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
                }
                return target
            } finally {
                if (temporary.exists()) temporary.delete()
            }
        }
    }

    private fun getText(url: String, maximumBytes: Int): String {
        if (!isTrustedDownloadUrl(url)) throw IOException("URL metadata pembaruan tidak tepercaya.")
        val request = Request.Builder()
            .url(url)
            .header("Accept", "application/vnd.github+json")
            .header("X-GitHub-Api-Version", "2022-11-28")
            .get()
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                if (response.code == 404 && url == LATEST_RELEASE_URL) return ""
                throw IOException("Pemeriksaan pembaruan gagal (HTTP ${response.code}).")
            }
            val body = response.body ?: throw IOException("Respons metadata pembaruan kosong.")
            if (body.contentLength() > maximumBytes) throw IOException("Metadata pembaruan terlalu besar.")
            val output = ByteArrayOutputStream(minOf(maximumBytes, 8 * 1024))
            body.byteStream().use { input ->
                val buffer = ByteArray(4096)
                var total = 0
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    total += count
                    if (total > maximumBytes) throw IOException("Metadata pembaruan terlalu besar.")
                    output.write(buffer, 0, count)
                }
            }
            return output.toByteArray().toString(Charsets.UTF_8)
        }
    }

    private data class ReleaseManifest(
        val versionCode: Int,
        val versionName: String,
        val releaseNotes: String,
        val apkName: String,
        val apkUrl: String,
        val apkSize: Long,
        val sha256: String,
        val minSdk: Int
    )

    private data class ReleaseAsset(val name: String, val url: String, val size: Long)

    private fun JSONArray.findAsset(expectedName: String): ReleaseAsset? {
        var match: ReleaseAsset? = null
        for (index in 0 until length()) {
            val item = optJSONObject(index) ?: continue
            if (item.optString("name") != expectedName) continue
            if (match != null) throw IOException("GitHub Release memiliki asset duplikat.")
            match = ReleaseAsset(
                name = item.optString("name"),
                url = item.optString("browser_download_url"),
                size = item.optLong("size", -1L)
            )
            if (!isTrustedDownloadUrl(match.url)) throw IOException("URL asset pembaruan tidak tepercaya.")
        }
        return match
    }

    companion object {
        const val APPLICATION_ID = "id.dw.terminal"
        const val UPDATE_MANIFEST_ASSET = "dw-update.json"
        const val LATEST_RELEASE_URL = "https://api.github.com/repos/denzumaru9/dw/releases/latest"
        const val UPDATE_DIRECTORY = "updates"
        const val APK_MIME_TYPE = "application/vnd.android.package-archive"
        const val MAX_APK_BYTES = 120L * 1024L * 1024L
        const val MAX_MANIFEST_BYTES = 64 * 1024
        const val MAX_RELEASE_JSON_BYTES = 256 * 1024
        const val MAX_RELEASE_NOTES_CHARS = 2000
        private val SHA256_PATTERN = Regex("[0-9a-f]{64}")
        private val TRUSTED_DOWNLOAD_HOSTS = setOf(
            "api.github.com",
            "github.com",
            "release-assets.githubusercontent.com",
            "objects.githubusercontent.com"
        )

        internal fun isCompatibleMinSdk(apkMinSdk: Int, deviceApi: Int): Boolean =
            apkMinSdk in 26..deviceApi

        internal fun sameSigningCertificateSet(candidate: Set<String>, installed: Set<String>): Boolean =
            candidate.isNotEmpty() && installed.isNotEmpty() && candidate == installed

        internal fun isTrustedDownloadUrl(value: String): Boolean {
            return try {
                val uri = URI(value)
                uri.scheme == "https" && uri.port in setOf(-1, 443) &&
                    uri.host?.lowercase()?.let(TRUSTED_DOWNLOAD_HOSTS::contains) == true &&
                    uri.userInfo == null && uri.fragment == null
            } catch (_: Exception) {
                false
            }
        }

        internal fun isSafeApkAssetName(value: String): Boolean =
            value.matches(Regex("[A-Za-z0-9][A-Za-z0-9._-]{0,100}\\.apk"))

        internal fun sha256Hex(bytes: ByteArray): String =
            hexDigest(MessageDigest.getInstance("SHA-256").digest(bytes))

        internal fun hexDigest(bytes: ByteArray): String =
            bytes.joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }
}

private fun File.isSymbolicLink(): Boolean =
    java.nio.file.Files.isSymbolicLink(toPath())
