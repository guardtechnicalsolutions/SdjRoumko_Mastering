from pathlib import Path
import re
root=Path("project")
app=root/"app/src/main"
java=app/"java/com/sdjroumko/mastering"
main=java/"MainActivity.kt"
s=main.read_text()

# Install the update checker once, after the Activity has its content view.
anchor="        setContentView(binding.root)"
if "UpdateManager(this).checkForUpdates()" not in s:
    if anchor not in s: raise SystemExit("Cannot locate MainActivity content view")
    s=s.replace(anchor, anchor+"\n        UpdateManager(this).checkForUpdates()",1)
main.write_text(s)

# Add a user-approved, in-app APK updater using the latest GitHub Release.
(java/"UpdateManager.kt").write_text(r'''package com.sdjroumko.mastering

import android.app.AlertDialog
import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.Settings
import android.widget.Toast
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

class UpdateManager(private val context: Context) {
    private val worker = Executors.newSingleThreadExecutor()
    private val api = "https://api.github.com/repos/guardtechnicalsolutions/SdjRoumko_Mastering/releases/latest"
    private val prefs = context.getSharedPreferences("app_updates", Context.MODE_PRIVATE)

    fun checkForUpdates() {
        worker.execute {
            try {
                val connection = (URL(api).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 8000
                    readTimeout = 10000
                    setRequestProperty("Accept", "application/vnd.github+json")
                    setRequestProperty("User-Agent", "SDJROUMKO-Mastering-Studio")
                }
                val body = connection.inputStream.bufferedReader().use { it.readText() }
                connection.disconnect()
                val release = JSONObject(body)
                val tag = release.optString("tag_name")
                val assets = release.getJSONArray("assets")
                var apkUrl: String? = null
                for (i in 0 until assets.length()) {
                    val asset = assets.getJSONObject(i)
                    if (asset.optString("name").endsWith(".apk", true)) {
                        apkUrl = asset.optString("browser_download_url")
                        break
                    }
                }
                val current = context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "0"
                if (apkUrl.isNullOrBlank() || compareVersions(tag, current) <= 0) return@execute
                (context as? android.app.Activity)?.runOnUiThread {
                    AlertDialog.Builder(context)
                        .setTitle("SDJROUMKO update available")
                        .setMessage("Version $tag is available. Download and install it now?")
                        .setNegativeButton("Later", null)
                        .setPositiveButton("UPDATE") { _, _ -> downloadAndInstall(apkUrl) }
                        .show()
                }
            } catch (_: Exception) {
                // Offline or no published release: keep the mastering app usable.
            }
        }
    }

    private fun compareVersions(remote: String, local: String): Int {
        fun parts(value: String) = value.trimStart('v','V').split(".").map { it.toIntOrNull() ?: 0 }
        val a = parts(remote); val b = parts(local)
        for (i in 0 until maxOf(a.size, b.size)) {
            val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }
            if (x != y) return x.compareTo(y)
        }
        return 0
    }

    private fun downloadAndInstall(url: String) {
        if (Build.VERSION.SDK_INT >= 26 && !context.packageManager.canRequestPackageInstalls()) {
            val intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                Uri.parse("package:" + context.packageName)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            Toast.makeText(context, "Allow installs from this app, then open the app and check for updates again.", Toast.LENGTH_LONG).show()
            return
        }
        try {
            val request = DownloadManager.Request(Uri.parse(url))
                .setTitle("SDJROUMKO Mastering update")
                .setDescription("Downloading application update")
                .setMimeType("application/vnd.android.package-archive")
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                .setDestinationInExternalFilesDir(context, Environment.DIRECTORY_DOWNLOADS, "sdjroumko-update.apk")
            val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
            val id = manager.enqueue(request)
            val receiver = object : BroadcastReceiver() {
                override fun onReceive(c: Context?, intent: Intent?) {
                    if (intent?.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1L) != id) return
                    try { context.unregisterReceiver(this) } catch (_: Exception) {}
                    val uri = manager.getUriForDownloadedFile(id)
                    if (uri == null) {
                        Toast.makeText(context, "Update download failed.", Toast.LENGTH_LONG).show()
                        return
                    }
                    val install = Intent(Intent.ACTION_VIEW).apply {
                        setDataAndType(uri, "application/vnd.android.package-archive")
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION)
                    }
                    context.startActivity(install)
                }
            }
            if (Build.VERSION.SDK_INT >= 33) context.registerReceiver(receiver,
                IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE), Context.RECEIVER_NOT_EXPORTED)
            else @Suppress("DEPRECATION") context.registerReceiver(receiver,
                IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE))
            Toast.makeText(context, "Update download started.", Toast.LENGTH_SHORT).show()
        } catch (e: Exception) {
            Toast.makeText(context, "Update error: ${e.message}", Toast.LENGTH_LONG).show()
        }
    }
}
''')

# Ensure required permissions are present.
manifest=app/"AndroidManifest.xml"
m=manifest.read_text()
for permission in ["android.permission.INTERNET","android.permission.REQUEST_INSTALL_PACKAGES"]:
    if permission not in m:
        m=m.replace("<manifest", "<manifest",1)
        pos=m.find(">",m.find("<manifest"))
        m=m[:pos+1]+"\n    <uses-permission android:name=\""+permission+"\" />"+m[pos+1:]
# Give Android's audio-processing workload a larger managed heap. This is
# important because PCM decoding and mastering temporarily hold several audio buffers.
if 'android:largeHeap=' not in m:
    m=m.replace('<application', '<application android:largeHeap="true"', 1)
manifest.write_text(m)

# Version metadata for the audio-import stability build.
gradle=root/"app/build.gradle.kts"
g=gradle.read_text()
g=re.sub(r'versionCode\s*=\s*\d+', 'versionCode = 41200', g)
g=re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "0.5.2"', g)
gradle.write_text(g)

# Replace whole-file ByteArray WAV import with a bounded-buffer stream decoder.
# This removes the simultaneous raw-file + decoded-PCM allocations that caused
# Android to run out of memory while importing long/high-resolution WAV files.
codec_files = []
for candidate in app.rglob("*.kt"):
    source = candidate.read_text()
    if "object WavCodec" in source and "fun read(" in source:
        codec_files.append((candidate, source))
if len(codec_files) != 1:
    raise SystemExit(f"Expected exactly one WavCodec implementation, found {len(codec_files)}")
codec_path, codec_source = codec_files[0]
match = re.search(r'fun\s+read\s*\(([^)]*)\)\s*:\s*[^={\n]+\{', codec_source)
if not match:
    raise SystemExit("Cannot locate WavCodec.read signature")
params = [part.strip() for part in match.group(1).split(",")]
if len(params) < 2 or ":" not in params[0] or ":" not in params[1]:
    raise SystemExit("Unexpected WavCodec.read parameters")
resolver_name = params[0].split(":", 1)[0].strip()
uri_name = params[1].split(":", 1)[0].strip()
body_open = match.end() - 1
depth = 0
body_close = -1
for index in range(body_open, len(codec_source)):
    if codec_source[index] == "{":
        depth += 1
    elif codec_source[index] == "}":
        depth -= 1
        if depth == 0:
            body_close = index
            break
if body_close < 0:
    raise SystemExit("Cannot parse WavCodec.read body")
new_body = "{\n        return readStreaming(" + resolver_name + ", " + uri_name + ")\n    }"
codec_source = codec_source[:body_open] + new_body + codec_source[body_close + 1:]
# Add the streaming implementation inside WavCodec, without disturbing other methods.
obj_start = codec_source.find("object WavCodec")
obj_open = codec_source.find("{", obj_start)
depth = 0
obj_close = -1
for index in range(obj_open, len(codec_source)):
    if codec_source[index] == "{":
        depth += 1
    elif codec_source[index] == "}":
        depth -= 1
        if depth == 0:
            obj_close = index
            break
if obj_close < 0:
    raise SystemExit("Cannot parse WavCodec object")
helper = r'''
    private fun readStreaming(resolver: android.content.ContentResolver, uri: android.net.Uri): WavData {
        val input = resolver.openInputStream(uri) ?: error("Cannot open selected audio file")
        input.use { stream ->
            fun readExact(count: Int): ByteArray {
                val result = ByteArray(count)
                var offset = 0
                while (offset < count) {
                    val n = stream.read(result, offset, count - offset)
                    if (n < 0) error("Unexpected end of WAV file")
                    offset += n
                }
                return result
            }
            fun u16(a: ByteArray, p: Int) =
                (a[p].toInt() and 255) or ((a[p + 1].toInt() and 255) shl 8)
            fun u32(a: ByteArray, p: Int): Long =
                (u16(a, p).toLong() or (u16(a, p + 2).toLong() shl 16))
            fun skipExact(count: Long) {
                var left = count
                while (left > 0) {
                    val skipped = stream.skip(left)
                    if (skipped > 0) left -= skipped
                    else {
                        if (stream.read() < 0) error("Unexpected end of WAV chunk")
                        left--
                    }
                }
            }

            val riff = readExact(12)
            require(String(riff, 0, 4, Charsets.US_ASCII) == "RIFF" &&
                    String(riff, 8, 4, Charsets.US_ASCII) == "WAVE") { "Unsupported WAV container" }
            var format = 0
            var channels = 0
            var sampleRate = 0
            var bits = 0
            while (true) {
                val header = try { readExact(8) } catch (_: Exception) {
                    error("WAV data chunk was not found")
                }
                val id = String(header, 0, 4, Charsets.US_ASCII)
                val chunkSize = u32(header, 4)
                require(chunkSize <= Int.MAX_VALUE.toLong()) { "WAV chunk is too large" }
                if (id == "fmt ") {
                    require(chunkSize >= 16) { "Invalid WAV format chunk" }
                    val fmt = readExact(chunkSize.toInt())
                    format = u16(fmt, 0)
                    channels = u16(fmt, 2)
                    sampleRate = u32(fmt, 4).toInt()
                    bits = u16(fmt, 14)
                    if (format == 0xFFFE && fmt.size >= 40) format = u16(fmt, 24)
                    if ((chunkSize and 1L) != 0L) skipExact(1)
                } else if (id == "data") {
                    require(channels in 1..2 && sampleRate in 8000..192000) { "Invalid WAV format" }
                    require((format == 1 && bits in listOf(16, 24, 32)) ||
                            (format == 3 && bits == 32)) {
                        "Supported WAV: PCM 16/24/32-bit or IEEE float 32-bit"
                    }
                    val bytesPerSample = bits / 8
                    require(chunkSize % bytesPerSample == 0L) { "Corrupt WAV data chunk" }
                    val sampleCount = (chunkSize / bytesPerSample).toInt()
                    require(sampleCount > 0 && sampleCount % channels == 0) { "Empty or invalid WAV audio" }
                    val samples = FloatArray(sampleCount)
                    val blockCapacity = (64 * 1024 / bytesPerSample) * bytesPerSample
                    val block = ByteArray(blockCapacity)
                    var remaining = chunkSize
                    var sampleIndex = 0
                    while (remaining > 0) {
                        val wanted = minOf(block.size.toLong(), remaining).toInt()
                        var received = 0
                        while (received < wanted) {
                            val n = stream.read(block, received, wanted - received)
                            if (n < 0) error("WAV data is truncated")
                            received += n
                        }
                        var offset = 0
                        while (offset < received) {
                            val value = when {
                                format == 3 -> java.lang.Float.intBitsToFloat(
                                    (block[offset].toInt() and 255) or
                                    ((block[offset + 1].toInt() and 255) shl 8) or
                                    ((block[offset + 2].toInt() and 255) shl 16) or
                                    (block[offset + 3].toInt() shl 24)
                                )
                                bits == 16 -> {
                                    val raw = (block[offset].toInt() and 255) or (block[offset + 1].toInt() shl 8)
                                    (if (raw >= 32768) raw - 65536 else raw) / 32768f
                                }
                                bits == 24 -> {
                                    var raw = (block[offset].toInt() and 255) or
                                        ((block[offset + 1].toInt() and 255) shl 8) or
                                        ((block[offset + 2].toInt() and 255) shl 16)
                                    if ((raw and 0x800000) != 0) raw = raw or -0x1000000
                                    raw / 8388608f
                                }
                                else -> {
                                    val raw = block[offset].toInt() or
                                        (block[offset + 1].toInt() shl 8) or
                                        (block[offset + 2].toInt() shl 16) or
                                        (block[offset + 3].toInt() shl 24)
                                    (raw.toDouble() / 2147483648.0).toFloat()
                                }
                            }
                            samples[sampleIndex++] = if (value.isFinite()) value.coerceIn(-1f, 1f) else 0f
                            offset += bytesPerSample
                        }
                        remaining -= received
                    }
                    return WavData(sampleRate, channels, samples)
                } else {
                    skipExact(chunkSize)
                    if ((chunkSize and 1L) != 0L) skipExact(1)
                }
            }
        }
    }
'''
codec_source = codec_source[:obj_close] + helper + "\n" + codec_source[obj_close:]
for import_line in [
    "import android.content.ContentResolver",
    "import android.net.Uri",
    "import java.io.InputStream"
]:
    if import_line not in codec_source:
        codec_source = import_line + "\n" + codec_source
codec_path.write_text(codec_source)
print("Replaced full-file WAV read with bounded 64 KB streaming decode.")

print("Added in-app updater and increased Android heap allowance for WAV decoding/mastering.")
