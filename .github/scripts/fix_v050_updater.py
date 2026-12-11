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
g=re.sub(r'versionCode\s*=\s*\d+', 'versionCode = 41100', g)
g=re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "0.5.1"', g)
gradle.write_text(g)
print("Added in-app updater and increased Android heap allowance for WAV decoding/mastering.")
