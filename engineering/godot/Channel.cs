using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using System.Threading;
namespace Needle {
// One private local pipe per launched player. The peer must be the specified GateCar parent process.
public sealed class Channel:IDisposable {
 [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
 static extern IntPtr CreateNamedPipeW(string name,uint access,uint mode,uint instances,uint outSize,uint inSize,uint timeout,IntPtr sa);
 [DllImport("kernel32.dll",SetLastError=true)]static extern bool ConnectNamedPipe(IntPtr pipe,IntPtr overlapped);
 [DllImport("kernel32.dll")]static extern bool GetNamedPipeClientProcessId(IntPtr pipe,out uint pid);
 [DllImport("kernel32.dll")]static extern bool ReadFile(IntPtr pipe,[Out]byte[] buf,uint count,out uint read,IntPtr ov);
 [DllImport("kernel32.dll")]static extern bool WriteFile(IntPtr pipe,byte[] buf,uint count,out uint wrote,IntPtr ov);
 [DllImport("kernel32.dll")]static extern bool CloseHandle(IntPtr file);
 [DllImport("kernel32.dll")]static extern bool DisconnectNamedPipe(IntPtr pipe);
 [DllImport("kernel32.dll")]static extern bool CancelIoEx(IntPtr pipe,IntPtr ov);
 readonly string path;
 readonly uint parentId;
 readonly Process parent;
 readonly Thread thread;
 readonly AutoResetEvent replyReady=new AutoResetEvent(false);
 public readonly Core core;
 volatile string incoming,outgoing;
 volatile bool closing,closed;
 IntPtr handle;
 double lastParentCheck;
 public string error;
 public Channel(Core service,string token,int parentPid) {
  core=service;
  Num.Require(Regex.IsMatch(token,"^[a-f0-9]{32}$"),"Invalid launch token");
  path=@"\\.\pipe\NeedleMini-"+token;
  parentId=(uint)parentPid;parent=Process.GetProcessById(parentPid);
  thread=new Thread(Serve){IsBackground=true,Name="Studio pipe"};thread.Start();
 }
 static string Arg(string name,string[] args){
  string prefix="--needle-"+name+"=";
  foreach(string raw in args)if(raw.StartsWith(prefix,StringComparison.Ordinal))return raw.Substring(prefix.Length);
  return "";
 }
 public static Channel Start(Func<IWorld> world, string[] args){
   string home=Path.GetFullPath(Arg("home",args)),plugin=Path.GetFullPath(Arg("plugin",args));
   Num.Require(Directory.Exists(home)&&Directory.Exists(plugin),"Missing working directories");
   bool diagnostic=Arg("diagnostic",args)=="yes";
   var service=new Core(home,plugin,world,diagnostic);
   return new Channel(service,Arg("token",args),int.Parse(Arg("parent",args)));
 }
 byte[] Read(int size) {
  var buffer=new byte[size];int offset=0;
  while(offset<size){
   uint n=0;byte[] dst=offset==0?buffer:new byte[size-offset];
   if(!ReadFile(handle,dst,(uint)dst.Length,out n,IntPtr.Zero)||n==0)throw new EndOfStreamException();
   if(offset>0)Buffer.BlockCopy(dst,0,buffer,offset,(int)n);offset+=(int)n;
  }
  return buffer;
 }
 void Write(byte[] data) {
   uint n=0;
   if(!WriteFile(handle,data,(uint)data.Length,out n,IntPtr.Zero)||n!=data.Length)throw new IOException("Studio disconnected");
 }
 void Serve(){
  try{
    handle=CreateNamedPipeW(path,0x80003,8,1,1048576,65536,500,IntPtr.Zero);
    if(handle==new IntPtr(-1))throw new IOException("Pipe creation "+Marshal.GetLastWin32Error());
    if(!ConnectNamedPipe(handle,IntPtr.Zero)&&Marshal.GetLastWin32Error()!=535)throw new IOException("Pipe connect");
    uint pid;
    if(!GetNamedPipeClientProcessId(handle,out pid)||pid!=parentId)throw new IOException("Unexpected client");
    while(!closing){
      int n=BitConverter.ToInt32(Read(4),0); if(n<2||n>1000000)throw new InvalidDataException("Request size");
      incoming=Encoding.UTF8.GetString(Read(n));replyReady.WaitOne();
      if(closing||outgoing==null)break;
      byte[] bytes=Encoding.UTF8.GetBytes(outgoing);
      Write(BitConverter.GetBytes(bytes.Length));Write(bytes);
      if(core.exit)break;
    }
  }catch(Exception e){if(!closing&&!(e is EndOfStreamException))error=e.Message;}
  finally{closed=true;}
 }
 public bool Update(){
  if(closed||closing)return false;
  double now=Core.Seconds();
  if(now-lastParentCheck>.35){
   lastParentCheck=now;
   if(parent.HasExited)return false;
  }
  core.Pump();
  string str=incoming;
  if(str!=null){
   incoming=null;
   outgoing=core.Invoke(str);
   replyReady.Set();
  }
  return !closed;
 }
 public void Dispose(){
   if(closing)return;
   closing=true;replyReady.Set();
   if(handle!=IntPtr.Zero&&handle!=new IntPtr(-1)){
    CancelIoEx(handle,IntPtr.Zero);DisconnectNamedPipe(handle);CloseHandle(handle);
   }
   if(thread.Join(350))replyReady.Dispose();
   parent.Dispose();core.Dispose();
 }
}
}
