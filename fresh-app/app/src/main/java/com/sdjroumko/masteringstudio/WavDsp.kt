package com.sdjroumko.masteringstudio
import java.io.ByteArrayOutputStream
import kotlin.math.*

data class Wav(val data:FloatArray,val channels:Int,val rate:Int)
object WavDsp{
 fun read(b:ByteArray):Wav{
  require(b.size>=44&&String(b,0,4)=="RIFF"&&String(b,8,4)=="WAVE"){"Not a PCM WAV file"}
  var p=12;var format=0;var ch=0;var sr=0;var bits=0;var start=-1;var size=0
  while(p+8<=b.size){val id=String(b,p,4);val n=u32(b,p+4).toInt().coerceAtMost(b.size-p-8);val q=p+8
   if(id=="fmt "){format=u16(b,q);ch=u16(b,q+2);sr=u32(b,q+4).toInt();bits=u16(b,q+14)}
   if(id=="data"){start=q;size=n;break};p=q+n+(n and 1)
  }
  require(start>=0&&ch in 1..2&&sr>=8000){"Invalid WAV header"}
  require(format==1&&bits in listOf(16,24,32)){"Supported formats: PCM 16/24/32 bit"}
  val bytes=bits/8;val out=FloatArray(size/bytes)
  for(i in out.indices){val o=start+i*bytes;out[i]=when(bits){
   16->s16(b,o)/32768f
   24->{var v=(b[o].toInt() and 255) or ((b[o+1].toInt() and 255) shl 8) or ((b[o+2].toInt() and 255) shl 16);if(v and 0x800000!=0)v=v or -0x1000000;v/8388608f}
   else->{val v=b[o].toInt() or (b[o+1].toInt() shl 8) or (b[o+2].toInt() shl 16) or (b[o+3].toInt() shl 24);(v.toDouble()/2147483648.0).toFloat()}
  }.coerceIn(-1f,1f)}
  return Wav(out,ch,sr)
 }
 fun master(input:FloatArray,ch:Int,sr:Int):FloatArray{
  require(input.isNotEmpty()&&ch in 1..2);val x=input.copyOf()
  // DC removal per channel
  for(c in 0 until ch){var sum=0.0;var n=0;for(i in c until x.size step ch){sum+=x[i];n++};val dc=(sum/n).toFloat();for(i in c until x.size step ch)x[i]-=dc}
  // Gentle 24 Hz high-pass
  val rc=1f/(2f*PI.toFloat()*24f);val dt=1f/sr;val alpha=rc/(rc+dt)
  for(c in 0 until ch){var py=0f;var px=0f;for(i in c until x.size step ch){val y=alpha*(py+x[i]-px);px=x[i];py=y;x[i]=y}}
  // Linked stereo compressor: 30 ms attack, 180 ms release, 2.2:1 above -18 dBFS
  val threshold=10f.pow(-18f/20f);val attack=exp(-1f/(sr*.030f));val release=exp(-1f/(sr*.180f));var env=0f
  for(frame in 0 until x.size/ch){var peak=0f;for(c in 0 until ch)peak=max(peak,abs(x[frame*ch+c]));val a=if(peak>env)attack else release;env=a*env+(1-a)*peak
   val g=if(env>threshold)(threshold+(env-threshold)/2.2f)/env else 1f
   for(c in 0 until ch)x[frame*ch+c]*=g
  }
  // Sample peak ceiling at -1 dBFS
  var peak=0f;for(v in x)peak=max(peak,abs(v));val ceiling=10f.pow(-1f/20f);val gain=if(peak>ceiling)ceiling/peak else 1f
  for(i in x.indices)x[i]=(x[i]*gain).coerceIn(-ceiling,ceiling)
  return x
 }
 fun write(x:FloatArray,ch:Int,sr:Int):ByteArray{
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
