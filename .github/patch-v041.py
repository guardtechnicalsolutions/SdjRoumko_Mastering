from pathlib import Path

root = Path("project")
main = root / "app/src/main/java/com/sdjroumko/mastering/MainActivity.kt"
s = main.read_text()

# The update dialog is not a startup dialog; disable this network request until
# a signed GitHub Releases channel exists.
s = s.replace("        checkForUpdates()\n", "")

# Keep the Activity compatible with AppCompatActivity's supported theme parent.
styles = root / "app/src/main/res/values/styles.xml"
t = styles.read_text().replace(
    "Theme.Material3.DayNight.NoActionBar",
    "Theme.MaterialComponents.DayNight.NoActionBar"
)
styles.write_text(t)

# Guard UI initialization and show a readable diagnostic instead of silently
# returning to the launcher if onCreate initialization fails.
old = """        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)"""
new = """        try {
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)"""
assert old in s, "Could not find MainActivity initialization block"
s = s.replace(old, new, 1)

old_end = """        binding.exportButton.setOnClickListener { exporter.launch("${sourceName}_${System.currentTimeMillis()}.wav") }
    }"""
new_end = """        binding.exportButton.setOnClickListener { exporter.launch("${sourceName}_${System.currentTimeMillis()}.wav") }
        } catch (t: Throwable) {
            val details = android.util.Log.getStackTraceString(t)
            val errorView = android.widget.TextView(this).apply {
                text = "SDJROUMKO MASTERING STUDIO\\n\\nStartup error: ${t.javaClass.simpleName}: ${t.message}\\n\\nLong-press to copy diagnostic."
                textSize = 15f
                setTextColor(android.graphics.Color.WHITE)
                setBackgroundColor(android.graphics.Color.rgb(7, 27, 50))
                setPadding(24, 32, 24, 32)
                setOnLongClickListener {
                    val cm = getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                    cm.setPrimaryClip(android.content.ClipData.newPlainText("Startup error", details))
                    Toast.makeText(this@MainActivity, "Diagnostic copied", Toast.LENGTH_SHORT).show()
                    true
                }
            }
            setContentView(errorView)
        }
    }"""
assert old_end in s, "Could not find MainActivity end block"
s = s.replace(old_end, new_end, 1)
main.write_text(s)

gradle = root / "app/build.gradle.kts"
g = gradle.read_text().replace('versionCode = 40000', 'versionCode = 40100').replace('versionName = "0.4.0"', 'versionName = "0.4.1"')
gradle.write_text(g)
