using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
namespace Needle {
// Controller schema NMF1. No target IDs, pose, collisions, race state, or future inputs.
public static class Wire {
 public const uint InputMagic=0x31464d4e,CommandMagic=0x31444d43;
 public static readonly string[] Kinds={"","mag","camera","photo","tof","imu","sonar","encoder","parameter"};
 static readonly byte[] empty=new byte[0];
 public static void Write(BinaryWriter w,Observation[] ports,int tick,bool onlyFresh=false){
  int count=0;
  foreach(var z in ports)if(!onlyFresh||z.fresh||tick==0)count++;
  w.Write(InputMagic);w.Write(tick);w.Write(count);
  foreach(var z in ports){
   if(onlyFresh&&!z.fresh&&tick!=0)continue;
   byte[] id=Encoding.UTF8.GetBytes(z.id),status=Encoding.UTF8.GetBytes(z.status);
   w.Write(Array.IndexOf(Kinds,z.kind));w.Write(id.Length);w.Write(z.seq);
   w.Write((z.valid?1:0)+(z.fresh?2:0));w.Write(z.age);w.Write(z.width);w.Write(z.height);w.Write(status.Length);
   w.Write(z.time);w.Write(z.delivered);
   byte[] image=z.pixels??empty,small=z.preview??empty,rgb=z.colors??empty,wave=z.raw??empty;
   w.Write(z.data.Length);w.Write(z.quality.Length);w.Write(z.aux.Length);w.Write(image.Length);w.Write(small.Length);w.Write(rgb.Length);w.Write(wave.Length);
   w.Write(id);w.Write(status);
   foreach(double v in z.data)w.Write(v);foreach(int v in z.quality)w.Write(v);foreach(double v in z.aux)w.Write(v);
   w.Write(image);w.Write(small);w.Write(rgb);w.Write(wave);
  }
 }
 public static Input Read(BinaryReader r,int tick) {
   Num.Require(r.ReadUInt32()==CommandMagic&&r.ReadInt32()==tick,"Control response header or tick mismatch");
   Input result=new Input(r.ReadDouble(),r.ReadDouble(),r.ReadDouble());result.Check();return result;
 }
}
// A single in-flight sample frame. Both writes and reads happen on the worker to bound stalls.
public sealed class ControllerProcess:IDisposable {
 readonly Process p;
 readonly AutoResetEvent work=new AutoResetEvent(false),done=new AutoResetEvent(false);
 readonly Thread worker;
 readonly StringBuilder errors=new StringBuilder();
 volatile bool closing;
 int index;
 Observation[] inputs;Input output;
 Exception fault;
 public ControllerProcess(string app,string script,string adapter=null){
   var file=Path.GetFullPath(app);
   Num.Require(File.Exists(file),"Controller missing");
   string args="";
   if(!string.IsNullOrEmpty(script)){
      Num.Require(script.IndexOf('"')<0&&File.Exists(script),"Python source missing");
      Num.Require(!string.IsNullOrEmpty(adapter)&&File.Exists(adapter),"SDK missing");
      args="-I -u \""+Path.GetFullPath(adapter)+"\" \""+Path.GetFullPath(script)+"\"";
   }
   p=new Process{StartInfo=new ProcessStartInfo(file,args){WorkingDirectory=Path.GetDirectoryName(file),UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true}};
   p.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)lock(errors){if(errors.Length<1200)errors.AppendLine(e.Data);}};
   if(!p.Start())throw new InvalidOperationException("Controller failed to start");
   p.BeginErrorReadLine();
   worker=new Thread(Pump){IsBackground=true,Name="Needle control"};worker.Start();
 }
 void Pump(){
   try{
    var stdin=new BinaryWriter(new BufferedStream(p.StandardInput.BaseStream,65536));
    var stdout=new BinaryReader(p.StandardOutput.BaseStream);
    while(!closing){
     work.WaitOne();if(closing)break;
     Wire.Write(stdin,inputs,index);stdin.Flush();output=Wire.Read(stdout,index);done.Set();
    }
   }catch(Exception e){fault=e;done.Set();}
 }
 public Input Step(Observation[] z,int tick) {
   if(closing||fault!=null)throw new InvalidOperationException("Controller disconnected");
   inputs=z;index=tick;work.Set();
   if(!done.WaitOne(tick==0?4000:200))throw new TimeoutException("Controller exceeded response timeout");
   if(fault!=null)lock(errors)throw new InvalidOperationException(fault.Message+" "+errors);
   return output;
 }
 public void Dispose(){
  if(closing)return;
  closing=true;work.Set();
  try{p.StandardInput.Close();}catch{}
  try{if(!p.HasExited&&!p.WaitForExit(120))p.Kill();}catch{}
  if(worker.Join(500)){work.Dispose();done.Dispose();}
  p.Dispose();
 }
}
}
