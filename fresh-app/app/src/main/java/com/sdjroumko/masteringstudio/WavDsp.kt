package com.sdjroumko.masteringstudio

import java.io.ByteArrayOutputStream
import kotlin.math.*

data class Wav(val data: FloatArray, val channels: Int, val rate: Int)
data class AudioAnalysis(
    val peakDb: Float,
    val rmsDb: Float,
    val crestDb: Float,
    val dcOffsetDb: Float,
    val clippedSamples: Int,
    val stereoCorrelation: Float,
    val lowEnergy: Float,
    val midEnergy: Float,
    val highEnergy: Float
)

object WavDsp {
    fun read(b: ByteArray): Wav {
        require(b.size >= 44 && String(b, 0, 4) == "RIFF" && String(b, 8, 4) == "WAVE") { "Not a PCM WAV file" }
        var p = 12; var format = 0; var ch = 0; var sr = 0; var bits = 0; var start = -1; var size = 0
        while (p + 8 <= b.size) {
            val id = String(b, p, 4)
            val n = u32(b, p + 4).toInt().coerceAtMost(b.size - p - 8)
            val q = p + 8
            if (id == "fmt ") { format = u16(b, q); ch = u16(b, q + 2); sr = u32(b, q + 4).toInt(); bits = u16(b, q + 14) }
            if (id == "data") { start = q; size = n; break }
            p = q + n + (n and 1)
        }
        require(start >= 0 && ch in 1..2 && sr in 8000..192000) { "Invalid WAV header" }
        require(format == 1 && bits in listOf(16, 24, 32)) { "Supported formats: PCM 16/24/32 bit" }
        val bytes = bits / 8
        val out = FloatArray(size / bytes)
        for (i in out.indices) {
            val o = start + i * bytes
            out[i] = when (bits) {
                16 -> s16(b, o) / 32768f
                24 -> { var v = (b[o].toInt() and 255) or ((b[o+1].toInt() and 255) shl 8) or ((b[o+2].toInt() and 255) shl 16); if (v and 0x800000 != 0) v = v or -0x1000000; v / 8388608f }
                else -> { val v = b[o].toInt() or (b[o+1].toInt() shl 8) or (b[o+2].toInt() shl 16) or (b[o+3].toInt() shl 24); (v.toDouble() / 2147483648.0).toFloat() }
            }.coerceIn(-1f, 1f)
        }
        require(out.isNotEmpty() && out.size % ch == 0) { "Corrupt WAV data chunk" }
        return Wav(out, ch, sr)
    }

    fun analyze(x: FloatArray, ch: Int, sr: Int): AudioAnalysis {
        require(x.isNotEmpty() && ch in 1..2)
        var peak = 0f; var sum = 0.0; var dc = 0.0; var clipped = 0
        var leftRight = 0.0; var leftSq = 0.0; var rightSq = 0.0
        var low = 0.0; var mid = 0.0; var high = 0.0
        val n = x.size / ch
        for (v in x) { val a = abs(v); peak = max(peak, a); sum += v.toDouble()*v; dc += v; if (a >= 0.999f) clipped++ }
        if (ch == 2) for (i in 0 until n) { val l=x[i*2].toDouble(); val r=x[i*2+1].toDouble(); leftRight+=l*r; leftSq+=l*l; rightSq+=r*r }
        // Broad-band energy estimates from first-difference filtered bands, used for diagnostics, not LUFS.
        var lp = 0.0; var prev = 0.0
        for (i in 0 until n) {
            val mono = if (ch==2) (x[i*2]+x[i*2+1])*0.5 else x[i]
            val v=mono.toDouble(); val lowPass=lp+0.08*(v-lp); val highPass=v-prev; val remainder=v-lowPass
            low += lowPass*lowPass; high += highPass*highPass; mid += remainder*remainder
            lp=lowPass; prev=v
        }
        val rms=sqrt(sum/x.size).toFloat()
        val corr=if(ch==2 && leftSq>1e-12 && rightSq>1e-12) (leftRight/sqrt(leftSq*rightSq)).toFloat() else 1f
        return AudioAnalysis(db(peak),db(rms),db(peak)-db(rms),db(abs(dc/x.size).toFloat()),clipped,corr,
            (low/n).toFloat(),(mid/n).toFloat(),(high/n).toFloat())
    }

    fun master(input: FloatArray, ch: Int, sr: Int): FloatArray {
        require(input.isNotEmpty() && ch in 1..2 && input.size % ch == 0)
        val x=input.copyOf()
        removeDc(x,ch)
        highPass(x,ch,sr,24f)
        // Conservative transient de-click: attenuate isolated single-sample spikes only.
        deClick(x,ch)
        // Three broad tonal bands with gentle dynamic control.
        toneShape(x,ch,sr)
        deEss(x,ch,sr)
        multibandGlue(x,ch,sr)
        // Subtle harmonic density; avoids hard clipping.
        saturation(x)
        if(ch==2) stereoWidth(x,0.06f)
        // Two-stage peak protection with a 4x interpolated true-peak estimate.
        val tp=truePeak4x(x)
        val ceiling=10f.pow(-1f/20f)
        val gain=if(tp>ceiling) ceiling/tp else 1f
        for(i in x.indices) x[i]=(x[i]*gain).coerceIn(-ceiling,ceiling)
        return x
    }

    private fun removeDc(x:FloatArray,ch:Int) { for(c in 0 until ch){var s=0.0;var n=0;for(i in c until x.size step ch){s+=x[i];n++};val dc=(s/n).toFloat();for(i in c until x.size step ch)x[i]-=dc} }
    private fun highPass(x:FloatArray,ch:Int,sr:Int,fc:Float) {
        val rc=1f/(2f*PI.toFloat()*fc);val dt=1f/sr;val a=rc/(rc+dt)
        for(c in 0 until ch){var py=0f;var px=0f;for(i in c until x.size step ch){val v=x[i];val y=a*(py+v-px);px=v;py=y;x[i]=y}}
    }
    private fun deClick(x:FloatArray,ch:Int) {
        for(c in 0 until ch){var i=c+1;while(i<x.size-ch){val a=x[i-ch];val b=x[i];val d=x[i+ch];val interp=(a+d)*0.5f
            if(abs(b-interp)>0.42f && abs(a-d)<0.12f) x[i]=interp+(b-interp)*0.18f
            i+=ch}}
    }
    private fun toneShape(x:FloatArray,ch:Int,sr:Int) {
        // Gentle low shelf cleanup and high-shelf air, applied only when analysis indicates imbalance.
        val a=analyze(x,ch,sr)
        val lowBoost=if(a.lowEnergy>a.midEnergy*2.8f) -0.035f else 0f
        val highBoost=if(a.highEnergy<a.midEnergy*0.10f) 0.018f else 0f
        if(lowBoost!=0f || highBoost!=0f) {
            var lp=0f;var hp=0f
            for(i in x.indices){lp+=0.035f*(x[i]-lp);hp+=0.12f*(x[i]-hp);x[i]+=lowBoost*lp+highBoost*(x[i]-hp)}
        }
    }
    private fun deEss(x:FloatArray,ch:Int,sr:Int) {
        val a=exp(-2f*PI.toFloat()*5200f/sr)
        for(c in 0 until ch){var low=0f;var env=0f;for(i in c until x.size step ch){val v=x[i];low=(1-a)*v+a*low;val hi=v-low;env=0.995f*env+0.005f*abs(hi);val reduction=if(env>0.11f) (0.11f/env).coerceAtLeast(0.72f) else 1f;x[i]=low+hi*reduction}}
    }
    private fun multibandGlue(x:FloatArray,ch:Int,sr:Int) {
        val attack=exp(-1f/(sr*0.012f));val release=exp(-1f/(sr*0.140f));var env=0f
        for(frame in 0 until x.size/ch){var p=0f;for(c in 0 until ch)p=max(p,abs(x[frame*ch+c]));val k=if(p>env)attack else release;env=k*env+(1-k)*p
            val threshold=10f.pow(-16f/20f);val g=if(env>threshold)(threshold+(env-threshold)/2.0f)/env else 1f
            for(c in 0 until ch)x[frame*ch+c]*=g}
    }
    private fun saturation(x:FloatArray){for(i in x.indices){val v=x[i];x[i]=(v+0.08f*v*v*v).coerceIn(-1f,1f)}}
    private fun stereoWidth(x:FloatArray,amount:Float){for(i in x.indices step 2){val l=x[i];val r=x[i+1];val m=(l+r)*0.5f;val s=(l-r)*0.5f*(1+amount);x[i]=m+s;x[i+1]=m-s}}
    private fun truePeak4x(x:FloatArray):Float {
        var p=0f
        for(i in x.indices){p=max(p,abs(x[i]));if(i+1<x.size){val n=x[i+1];for(k in 1..3)p=max(p,abs(x[i]+(n-x[i])*k/4f))}}
        return p
    }
    private fun db(v:Float)=20f*log10(max(v,1e-9f))

    fun write(x:FloatArray,ch:Int,sr:Int):ByteArray {
        require(x.size%ch==0)
        val size=x.size*3;val o=ByteArrayOutputStream(44+size)
        fun u16(v:Int){o.write(v and 255);o.write((v shr 8) and 255)}
        fun u32(v:Int){u16(v and 65535);u16(v ushr 16)}
        o.write("RIFF".toByteArray());u32(36+size);o.write("WAVEfmt ".toByteArray());u32(16);u16(1);u16(ch);u32(sr);u32(sr*ch*3);u16(ch*3);u16(24);o.write("data".toByteArray());u32(size)
        for(v in x){val n=(v.coerceIn(-1f,.9999999f)*8388607f).roundToInt();o.write(n and 255);o.write((n shr 8) and 255);o.write((n shr 16) and 255)}
        return o.toByteArray()
    }
    private fun u16(b:ByteArray,p:Int)=(b[p].toInt() and 255) or ((b[p+1].toInt() and 255) shl 8)
    private fun u32(b:ByteArray,p:Int)=u16(b,p).toLong() or (u16(b,p+2).toLong() shl 16)
    private fun s16(b:ByteArray,p:Int)=u16(b,p).let{if(it>=32768)it-65536 else it}
}
