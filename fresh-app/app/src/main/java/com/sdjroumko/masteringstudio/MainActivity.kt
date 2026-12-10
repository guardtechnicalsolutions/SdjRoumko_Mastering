package com.sdjroumko.masteringstudio
import android.content.ContentValues
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private val navy=Color(0xFF071B32)
private val gold=Color(0xFFF2B632)
private val panel=Color(0xFF102A45)

class MainActivity:ComponentActivity(){
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState);window.statusBarColor=android.graphics.Color.rgb(7,27,50);window.navigationBarColor=android.graphics.Color.rgb(7,27,50);setContent{Studio()}}
}
@Composable fun Studio(){
 val ctx=androidx.compose.ui.platform.LocalContext.current
 val scope= rememberCoroutineScope()
 var fileName by remember{mutableStateOf("No audio loaded")}
 var samples by remember{mutableStateOf<FloatArray?>(null)}
 var mastered by remember{mutableStateOf<FloatArray?>(null)}
 var rate by remember{mutableIntStateOf(44100)}
 var channels by remember{mutableIntStateOf(2)}
 var status by remember{mutableStateOf("Import a WAV file to begin")}\n var report by remember{mutableStateOf<AudioAnalysis?>(null)}
 var working by remember{mutableStateOf(false)}
 val picker= rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()){uri->
  if(uri!=null) scope.launch { working=true;status="Reading source WAV";try{
   val w=withContext(Dispatchers.IO){WavDsp.read(ctx.contentResolver.openInputStream(uri)!!.use{it.readBytes()})}
   samples=w.data;rate=w.rate;channels=w.channels;fileName=uri.lastPathSegment?: "WAV audio";mastered=null;report=null;status="Source loaded successfully"
  }catch(e:Exception){status="Import error: "+(e.message?: "unknown")};working=false }
 }
 MaterialTheme(colorScheme=darkColorScheme(primary=gold,background=navy,surface=panel)){
  Column(Modifier.fillMaxSize().background(navy).verticalScroll(rememberScrollState()).padding(20.dp)){
   Text("SDJROUMKO",color=gold,fontSize=15.sp,letterSpacing=4.sp)
   Text("MASTERING STUDIO",color=Color.White,fontSize=27.sp)
   Text("FRESH ANDROID EDITION 1.0.0",color=gold,fontSize=11.sp)
   Spacer(Modifier.height(22.dp))
   Card(colors=CardDefaults.cardColors(containerColor=panel)){Column(Modifier.fillMaxWidth().padding(16.dp)){
    Text("SOURCE AUDIO",color=gold);Text(fileName,color=Color.White,modifier=Modifier.padding(vertical=10.dp))
    Button(onClick={picker.launch(arrayOf("audio/wav","audio/x-wav","application/octet-stream"))},enabled=!working,modifier=Modifier.fillMaxWidth()){Text("IMPORT WAV")}
   }}
   Spacer(Modifier.height(18.dp));Text("AUTO MASTER ENGINE",color=gold)
   Text("Adaptive tonal analysis • transient cleanup • de-essing • dynamics • stereo control • peak safety",color=Color.LightGray,fontSize=12.sp)
   Spacer(Modifier.height(10.dp))
   Button(onClick={val input=samples?:return@Button;scope.launch{working=true;status="Analysing and mastering";try{report=withContext(Dispatchers.Default){WavDsp.analyze(input,channels,rate)};mastered=withContext(Dispatchers.Default){WavDsp.master(input,channels,rate)};status="AUTO processing completed"}catch(e:Exception){status="Mastering error: "+(e.message?: "unknown")};working=false}},enabled=samples!=null&&!working,modifier=Modifier.fillMaxWidth()){Text("RUN AUTO MASTER")}
   Spacer(Modifier.height(14.dp))
   Card(colors=CardDefaults.cardColors(containerColor=panel)){Column(Modifier.padding(16.dp)){Text("OUTPUT FORMAT",color=gold);Text("24-bit PCM WAV • source sample rate • offline processing",color=Color.White,fontSize=13.sp)}}
   Spacer(Modifier.height(14.dp))
   Button(onClick={val audio=mastered?:return@Button;scope.launch{working=true;try{
    val bytes=withContext(Dispatchers.Default){WavDsp.write(audio,channels,rate)}
    val cv=ContentValues().apply{put(MediaStore.Downloads.DISPLAY_NAME,"SDJROUMKO_Mastered_24bit.wav");put(MediaStore.Downloads.MIME_TYPE,"audio/wav");put(MediaStore.Downloads.RELATIVE_PATH,Environment.DIRECTORY_DOWNLOADS)}
    val uri=ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,cv)!!
    ctx.contentResolver.openOutputStream(uri)!!.use{it.write(bytes)};status="Saved in Downloads"
   }catch(e:Exception){status="Export error: "+(e.message?: "unknown")};working=false}},enabled=mastered!=null&&!working,modifier=Modifier.fillMaxWidth()){Text("EXPORT MASTERED WAV")}
   Spacer(Modifier.height(14.dp));Text(status,color=gold,fontSize=12.sp)
   if(working)LinearProgressIndicator(Modifier.fillMaxWidth(),color=gold)
   Spacer(Modifier.height(22.dp));Text("All processing stays on this device.",color=Color.Gray,fontSize=11.sp)
  }
 }
}
