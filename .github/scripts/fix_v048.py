from pathlib import Path
import re

root = Path("project")
app = root / "app/src/main/java/com/sdjroumko/mastering"
main = app / "MainActivity.kt"
s = main.read_text()

# Preserve the root View fix that prevents the v0.4.6/0.4.7 parent exception.
if '(binding.root.parent as? android.view.ViewGroup)?.removeView(binding.root)' not in s:
    anchor = '        binding = ActivityMainBinding.inflate(layoutInflater)\n        setContentView(binding.root)'
    if anchor not in s:
        raise SystemExit("Cannot locate activity root setup")
    s = s.replace(anchor, '        binding = ActivityMainBinding.inflate(layoutInflater)\n        (binding.root.parent as? android.view.ViewGroup)?.removeView(binding.root)\n        setContentView(binding.root)', 1)

# Remove online update check from app startup.
s, removed = re.subn(r'(?m)^\s*checkForUpdates\(\)\s*$', '', s)
if removed != 1:
    raise SystemExit(f"Expected one startup update check, removed {removed}")

# Move the full-file WAV report off the main thread.
pat = r'(?m)^(\s*)val data = WavCodec\.read\(contentResolver, uri\)\s*\n(\s*)runOnUiThread \{'
s, n = re.subn(pat, lambda m: m.group(1)+'val data = WavCodec.read(contentResolver, uri)\n'+m.group(1)+'val report = Analyzer.report(data)\n'+m.group(2)+'runOnUiThread {', s, count=1)
if n != 1:
    raise SystemExit("WAV read callback not found")
if 'binding.analysis.text = Analyzer.report(data)' not in s:
    raise SystemExit("WAV report assignment not found")
s = s.replace('binding.analysis.text = Analyzer.report(data)', 'binding.analysis.text = report', 1)

# Move expensive original/master reports out of the UI callback.
pat = r'(?m)^(\s*)val result = MasterEngine\.master\(input, settings\)\s*\n(\s*)runOnUiThread \{'
s, n = re.subn(pat, lambda m: m.group(1)+'val result = MasterEngine.master(input, settings)\n'+m.group(1)+'val combinedReport = "ORIGINAL\\n${Analyzer.report(input)}\\n\\nMASTER\\n${Analyzer.report(result)}"\n'+m.group(2)+'runOnUiThread {', s, count=1)
if n != 1:
    raise SystemExit("Mastering result callback not found")
old = 'binding.analysis.text = "ORIGINAL\\n${Analyzer.report(input)}\\n\\nMASTER\\n${Analyzer.report(result)}"'
if old not in s:
    raise SystemExit("Mastering report expression not found")
s = s.replace(old, 'binding.analysis.text = combinedReport', 1)

# Move A/B loudness passes and sample-buffer allocation off UI.
start = s.index('    private fun togglePreview() {')
end = s.index('    private fun play(', start)
toggle = '''    private fun togglePreview() {
        val original = loaded ?: return
        val master = mastered ?: return
        stopPreview()
        val auditionIsMaster = playingMaster
        playingMaster = !playingMaster
        binding.previewButton.text = if (playingMaster) "PREVIEW MASTER / A-B" else "PREVIEW ORIGINAL / A-B"
        executor.execute {
            try {
                val originalLufs = Analyzer.integratedLufs(original)
                val masterLufs = Analyzer.integratedLufs(master)
                val reference = minOf(originalLufs, masterLufs)
                val source = if (auditionIsMaster) master else original
                val sourceLufs = if (auditionIsMaster) masterLufs else originalLufs
                val gain = if (sourceLufs > -70f && reference > -70f)
                    Math.pow(10.0, ((reference - sourceLufs) / 20.0).toDouble()).toFloat()
                else 1f
                val audition = WavData(source.sampleRate, source.channels,
                    FloatArray(source.samples.size) { source.samples[it] * gain })
                play(audition, auditionIsMaster)
            } catch (e: Exception) {
                runOnUiThread { binding.status.text = "Preview error: ${e.message}" }
            }
        }
    }

'''
s = s[:start] + toggle + s[end:]
main.write_text(s)

# Replace costly per-sample sin/cos true-peak routine with precomputed FIR weights
# and evaluation at local extrema. The UI label continues to call it an estimate.
analyzer = app / "Analyzer.kt"
a = analyzer.read_text()
pattern = r'    /\*\* Four-times inter-sample estimate;.*?    fun crestFactorDb'
replacement = '''    /** Fast 4x inter-sample peak estimate using precomputed FIR weights. */
    private val truePeakWeights: Array<FloatArray> = Array(3) { phaseIndex ->
        val fraction = (phaseIndex + 1) * 0.25
        val weights = FloatArray(12) { index ->
            val tap = index - 5
            val distance = tap.toDouble() - fraction
            val sinc = if (abs(distance) < 1e-9) 1.0 else sin(Math.PI * distance) / (Math.PI * distance)
            val z = distance / 6.0
            val window = if (abs(z) >= 1.0) 0.0 else 0.42 + 0.5 * cos(Math.PI * z) + 0.08 * cos(2.0 * Math.PI * z)
            (sinc * window).toFloat()
        }
        val norm = weights.sum().takeIf { abs(it) > 1e-9f } ?: 1f
        for (i in weights.indices) weights[i] /= norm
        weights
    }

    fun truePeakApprox(d: WavData): Float {
        val channels = d.channels
        val frames = d.samples.size / channels
        if (frames == 0) return 0f
        var samplePeak = 1e-12f
        for (sample in d.samples) samplePeak = max(samplePeak, abs(sample))
        var peak = samplePeak
        for (frame in 0 until frames) {
            for (ch in 0 until channels) {
                val current = abs(d.samples[frame * channels + ch])
                val previous = if (frame > 0) abs(d.samples[(frame - 1) * channels + ch]) else -1f
                val next = if (frame + 1 < frames) abs(d.samples[(frame + 1) * channels + ch]) else -1f
                if (current < previous || current < next) continue
                for (weights in truePeakWeights) {
                    var sum = 0.0
                    for (index in weights.indices) {
                        val sourceFrame = frame + index - 5
                        if (sourceFrame in 0 until frames) {
                            sum += d.samples[sourceFrame * channels + ch] * weights[index]
                        }
                    }
                    peak = max(peak, abs(sum.toFloat()))
                }
            }
        }
        return peak.coerceAtLeast(1e-12f)
    }

    fun crestFactorDb'''
a, count = re.subn(pattern, replacement, a, flags=re.S, count=1)
if count != 1:
    raise SystemExit("Could not locate old true-peak routine")
analyzer.write_text(a)

gradle = root / "app/build.gradle.kts"
g = gradle.read_text()
g = re.sub(r'versionCode\s*=\s*\d+', 'versionCode = 40800', g)
g = re.sub(r'versionName\s*=\s*"[^"]+"', 'versionName = "0.4.8"', g)
gradle.write_text(g)
print("All audited v0.4.8 fixes applied.")
