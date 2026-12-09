from pathlib import Path
import re

p = Path("project/app/src/main/java/com/sdjroumko/mastering/MasterEngine.kt")
s = p.read_text()

# Cache the 3 fractional-phase FIR kernels once. Never calculate sin/cos per audio sample.
anchor = "object MasterEngine {"
if "private val limiterWeights:" not in s:
    s = s.replace(anchor, anchor + """
    private val limiterWeights: Array<FloatArray> = Array(3) { phaseIndex ->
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

""", 1)

start = s.index("    /** 4-phase, 12-tap windowed-sinc inter-sample peak estimate, linked across stereo. */")
end_marker = "    private fun dither24(x: FloatArray) {"
end = s.index(end_marker, start)
replacement = '''    /** Fast 4x inter-sample peak estimate at local sample maxima, linked across stereo. */
    private fun linkedTruePeakLimiter(x: FloatArray, channels: Int, sampleRate: Int, ceilingDb: Float, lookAheadSec: Float, releaseSec: Float) {
        val frames = x.size / channels
        if (frames == 0) return
        val ceiling = 10f.pow(ceilingDb.coerceIn(-6f, -0.1f) / 20f)
        val peaks = FloatArray(frames)

        // Evaluate oversampled phases only around local maxima; the FIR coefficients are cached.
        for (frame in 0 until frames) {
            var framePeak = 0f
            for (ch in 0 until channels) {
                val current = abs(x[frame * channels + ch])
                framePeak = max(framePeak, current)
                val previous = if (frame > 0) abs(x[(frame - 1) * channels + ch]) else -1f
                val next = if (frame + 1 < frames) abs(x[(frame + 1) * channels + ch]) else -1f
                if (current < previous || current < next) continue

                for (weights in limiterWeights) {
                    var sum = 0.0
                    var weightSum = 0.0
                    for (tapIndex in weights.indices) {
                        val sourceFrame = frame + tapIndex - 5
                        if (sourceFrame in 0 until frames) {
                            val weight = weights[tapIndex].toDouble()
                            sum += x[sourceFrame * channels + ch] * weight
                            weightSum += weight
                        }
                    }
                    if (abs(weightSum) > 1e-12) framePeak = max(framePeak, abs((sum / weightSum).toFloat()))
                }
            }
            peaks[frame] = framePeak
        }

        val look = max(1, (sampleRate * lookAheadSec).roundToInt())
        val futureMax = FloatArray(frames)
        val deque = IntArray(frames)
        var head = 0
        var tail = 0
        for (i in frames - 1 downTo 0) {
            while (tail > head && peaks[deque[tail - 1]] <= peaks[i]) tail--
            deque[tail++] = i
            while (tail > head && deque[head] > i + look) head++
            futureMax[i] = peaks[deque[head]]
        }

        val release = exp((-1.0 / (releaseSec * sampleRate))).toFloat()
        var envelope = 1f
        for (frame in 0 until frames) {
            val wanted = if (futureMax[frame] > ceiling) ceiling / futureMax[frame] else 1f
            envelope = if (wanted < envelope) wanted else min(wanted, release * envelope + (1f - release))
            for (ch in 0 until channels) x[frame * channels + ch] *= envelope
        }
        for (i in x.indices) x[i] = x[i].coerceIn(-ceiling, ceiling)
    }

'''
s = s[:start] + replacement + s[end:]

# Avoid leaving any references to the old per-sample trigonometric interpolator.
if "interpolateSinc(" in s:
    raise SystemExit("Old interpolateSinc routine still referenced after replacement")

p.write_text(s)

g = Path("project/app/build.gradle.kts")
gs = g.read_text()
gs = re.sub(r'versionCode\\s*=\\s*\\d+', 'versionCode = 40900', gs)
gs = re.sub(r'versionName\\s*=\\s*"[^"]+"', 'versionName = "0.4.9"', gs)
g.write_text(gs)
print("v0.4.9 optimized limiter patch applied.")
