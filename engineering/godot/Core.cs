using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
namespace Needle {
// The workshop may verify the built instance. This is never part of controller I/O.
[Serializable] public class InstanceReading {
 public string configuration,source;
 public double mass,cg,cgy,cgz,ix,iy,iz;
 public int wheels,shapes;
}
public interface IAssemblyReading {
 InstanceReading ReadInstance();
}
[Serializable] public class Reply {
 public bool ok,paused=true,alive=true,record;
 public string error="",reason="",version="3.3.3",runner="Godot 4.6.3 / Jolt 3D",config="",name="";
 public double wall,lag;
 public int pid,steps,records,decisions;
 public long bytes;
 public Frame frame;
 public Count[] counters;
 public InstanceReading instance;
}
[Serializable] public class Count {
 public string id;
 public int attempts,samples,delivered,peak,lost,fields,rows;
}
public sealed class Core:IDisposable {
 readonly string root,plugin;
 readonly Func<IWorld> make;
 readonly bool verify;
 public bool exit;
 public Run run;
 public Journal log;
 ControllerProcess process;
 string id="",why="";
 readonly int pid;
 double lastRequest,mark,elapsed,lag;
 public Core(string directory,string source,Func<IWorld> factory,bool diagnostic){
  root=directory;plugin=source;make=factory;verify=diagnostic;
  pid=Process.GetCurrentProcess().Id;lastRequest=Seconds();
 }
 public static double Seconds(){return Stopwatch.GetTimestamp()/(double)Stopwatch.Frequency;}
 void Shutdown(){
  if(log!=null){log.Dispose();log=null;}
  if(run!=null){run.Dispose();run=null;}
  if(process!=null){process.Dispose();process=null;}
 }
 public void Dispose(){Shutdown();}
 ControllerProcess StartController(string select){
  string sdk=Path.Combine(plugin,"sdk");
  string runtime=Path.Combine(plugin,"runtime");
  if(select=="py"||select=="local-py"){
   string py=select=="py"?Path.Combine(sdk,"guide.py"):Path.Combine(root,"chosen","controller.py");
   return new ControllerProcess(Path.Combine(runtime,"python","python.exe"),py,Path.Combine(sdk,"needle.py"));
  }
  if(select=="c"||select=="cpp")return new ControllerProcess(Path.Combine(runtime,"examples","guide-"+select+".exe"),null);
  if(select=="local-native")return new ControllerProcess(Path.Combine(root,"chosen","controller.exe"),null);
  throw new ArgumentException("Select an available local controller");
 }
 public void Load(Config cfg,string control,bool record) {
  Num.Require(run==null||run.paused,"Pause before changing camera or configuration");
  cfg.Check();
  // Build and validate the physics before granting control.
  Shutdown();id=control??"";
  var engine=make();
  try{
   run=new Run(cfg,engine);
   if(cfg.mode=="external"){process=StartController(id);run.controller=process.Step;}
   log=new Journal(root,run,record);run.record=log.Write;
   elapsed=lag=0;why="ready";
  }catch{
   if(run==null)engine.Dispose();Shutdown();throw;
  }
 }
 public void Stop(string reason){
  if(run==null)return;
  run.paused=true;
  why=reason;
  if(log!=null)log.Bookmark(run);
 }
 void Drive(){
  run.Step();
  if(run.paused)Stop(run.complete?run.judge.state.finish:"debug_contact");
 }
 public void Pump(){
  if(run==null||run.paused||exit)return;
  double now=Seconds(),dt=now-mark;
  if(now-lastRequest>2.25){Stop("lost_client");return;}
  mark=now;
  lag+=Math.Max(0,dt);elapsed+=Math.Max(0,dt);
  try{
    int work=0;
    while(lag+1e-10>=Num.DT&&!run.paused&&work++<8){
      Drive();lag-=Num.DT;
    }
    if(lag>1.25&&!run.paused)Stop("slow_machine");
  }catch(Exception e){Stop("paused: "+e.Message);}
 }
 public Reply Invoke(Request req){
  lastRequest=Seconds();
  if(req.op=="shutdown"){Stop("closed");exit=true;return new Reply{ok=true,alive=false};}
  if(req.op=="load"){
    Num.Require(req.config!=null,"Configuration required");
    Load(req.config,req.id,req.record);
  }
  if(req.op=="ping")return State(req,false);
  Num.Require(run!=null,"No vehicle loaded");
  switch(req.op){
   case "load":case "frame":case "info":break;
   case "run":
    Num.Require(!run.complete,"Reset before another run");
    if(run.paused){
      if(req.input!=null){req.input.Check();run.requested=req.input;}
      mark=Seconds();run.paused=false;why="";
    }
    break;
   case "pause":Stop("paused");break;
   case "reset":
     Stop("reset");
     Load(run.cfg,id,log.enabled);break;
   case "step":
     Num.Require(run.paused&&!run.complete,"Pause before stepping");
     if(req.input!=null){req.input.Check();run.requested=req.input;}
     run.Step();why=run.complete?run.judge.state.finish:"step";
     log.Bookmark(run);break;
   case "input":
     Num.Require(run.cfg.mode=="manual"&&req.input!=null,"Manual driving is not active");
     req.input.Check();run.requested=req.input;return State(req,false);
   case "fault":
     run.bank.Fault(req.id,req.value);
     run.judge.Log(run.tick,"fault",req.id,req.value);
     if(log.enabled&&run.paused)log.Bookmark(run);
     break;
   case "pal":
     Num.Require(!run.cfg.camera.Line&&(req.level==80||req.level==160||req.level==320),"Invalid PAL output width");
     int width=(int)req.level;
     if(run.cfg.camera.palWidth!=width){
       run.cfg.camera.palWidth=width;
       foreach(var port in run.bank.ports)port.ResizePal(width);
       run.judge.Log(run.tick,"pal","",width.ToString());
       if(log.enabled&&run.paused)log.Bookmark(run);
     }
     break;
   case "light":
     run.cfg.light=Num.Finite(req.level,.05,4,"light");
     run.judge.Log(run.tick,"light","",req.level.ToString("F3"));if(log.enabled&&run.paused)log.Bookmark(run);break;
   case "advance":
     Num.Require(verify&&run.paused,"Test stepping unavailable");
     Num.Finite(req.n,1,20000,"step batch");
     if(req.input!=null){req.input.Check();run.requested=req.input;}
     for(int i=0;i<req.n&&!run.complete;i++)run.Step();
     log.Bookmark(run);why="test";break;
   case "switch":case "cut":
    Num.Require(verify,"Referee commands are not exposed to controllers");
    if(req.op=="cut")run.judge.Cut(run.tick,Num.Finite(req.level,.5,2.5,"down time"));
    else{Num.Finite(req.n,0,run.field.gates.Length-1,"gate");run.judge.Set(run.tick,req.n);}
     if(log.enabled&&run.paused)log.Bookmark(run);
    break;
   default:throw new ArgumentException("Unknown studio operation");
  }
  return State(req,true);
 }
 Reply State(Request req,bool frame){
  var r=new Reply{ok=true,wall=elapsed,lag=lag,reason=why,pid=pid};
  if(run==null)return r;
  r.paused=run.paused;r.steps=run.tick;r.decisions=run.decisions;r.runner=run.world.Name;
  r.name=run.cfg.car.name;r.config=run.cfg.camera.kind;
  if((req.op=="load"||req.op=="reset"||req.op=="info")&&run.world is IAssemblyReading){
    r.instance=((IAssemblyReading)run.world).ReadInstance();
    r.instance.configuration=run.cfg.camera.kind;r.instance.source=run.cfg.car.source;
  }
  r.record=log.enabled;r.records=(int)log.frames;r.bytes=log.bytes;
  if(frame){
    r.frame=run.Snapshot(req.offset,req.raw);
    if(req.op=="info"||r.paused||run.complete)r.counters=run.bank.ports.Select(s=>new Count{id=s.d.id,attempts=s.attempts,samples=s.samples,delivered=s.delivered,peak=s.peak,lost=s.lost,
      fields=s.camera==null?0:s.camera.fields,rows=s.camera==null?0:s.camera.lines}).ToArray();
  }
  return r;
 }
 public string Invoke(string payload) {
  try{return Json.Put(Invoke(Json.Get<Request>(payload)));}
  catch(Exception e){return Json.Put(new Reply{ok=false,error=e.Message,pid=pid,paused=run==null||run.paused});}
 }
}
}
