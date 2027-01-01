using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Collections.Generic;
namespace Needle {
// Triggered inside the plugin's fixed-step loop. A condition must clear before rearming.
[Serializable] public class PauseRules {
 public bool contact,loss,offset,blank,pass,penalty,stalled,at;
 public double ratio=.6;
 public int weak=80,hold=25,cut=148,atMs=1000;
 int streakLow,streakOffset,streakBlank,streakStop,lastPass,lastPenalty,seq=-1;
 bool hit,bare,timed;
 public void Arm(Run run){
  Num.Finite(ratio,.01,1,"mag ratio");
  Num.Require(weak>=0&&weak<=8190&&hold>=5&&hold<=3000&&cut>=0&&cut<=255&&atMs>=5&&atMs<=3600000,"Invalid breakpoint setting");
  lastPass=run.judge.state.completed;
  lastPenalty=run.judge.state.penalty;
  hit=run.drive.car.contact!=0;
 }
 bool Rising(ref int count,bool condition){
  count=condition?count+1:0;
  return count==(hold+4)/5;
 }
 public string Evaluate(Run run){
  var car=run.drive.car;
  string reason="";
  if(contact&&car.contact!=0&&!hit)reason="碰撞";
  hit=car.contact!=0;
  if(pass&&run.judge.state.completed>lastPass)reason="通过电磁门";
  if(penalty&&run.judge.state.penalty>lastPenalty)reason="新增罚时";
  lastPass=run.judge.state.completed;lastPenalty=run.judge.state.penalty;
  if(stalled&&Rising(ref streakStop,Math.Abs(run.command.speed)>.35&&Math.Abs(car.speed)<.035))reason="有驱动但车速近零";
  if(loss||offset||blank){
    double left=-1,right=-1;
    Observation eye=null;
    foreach(var p in run.bank.latest){
      if(p.kind=="camera"&&p.valid&&eye==null)eye=p;
      if(!p.valid||p.kind!="mag"||p.data.Length==0)continue;
      if(p.id=="coilL")left=p.data[0];
      if(p.id=="coilR")right=p.data[0];
    }
    if(loss&&Rising(ref streakLow,left<0||right<0||left+right<=weak))reason="电磁丢线或缺路";
    if(offset&&Rising(ref streakOffset,left>=0&&right>=0&&left+right>weak&&Math.Abs(left-right)>=(left+right)*ratio))reason="电磁差比越界";
    if(blank){
      if(eye==null||eye.pixels==null){bare=true;seq=-1;}
      else if(eye.seq!=seq){
        seq=eye.seq;bare=true;
        foreach(byte v in eye.pixels)if(v>=cut){bare=false;break;}
      }
      if(Rising(ref streakBlank,bare))reason="视觉无亮点或无帧";
    }
  }
  if(at&&!timed&&run.tick*5>=atMs){timed=true;reason="到达设定时间";}
  return reason;
 }
}
// Bounded high-rate scope history for the host transport. It is never sent to a controller.
[Serializable] public sealed class ScopePoint {
 public int tick;
 public double t;
 public double[] measures;
 public Input drive;
 public ScopeCar car;
 public ScopeRace race;
 public List<ScopePort> sensors=new List<ScopePort>();
 public int bytes;
}
[Serializable] public sealed class ScopeCar {
 public double speed,suction,servo;
 public int contact;
}
[Serializable] public sealed class ScopeRace {
 public int completed,penalty;
}
[Serializable] public sealed class ScopePort {
 public string id,kind,image;
 public int width,height,seq;
 public bool valid=true;
 public double time;
 public double[] data,aux;
}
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
 public string error="",reason="",version="3.7.0",runner="Godot 4.6.3 / Jolt 3D",config="",name="";
 public double wall,lag;
 public int pid,steps,records,decisions;
 public long bytes;
 public Frame frame;
 public Count[] counters;
 public ScopePoint[] samples;
 public double[] measures;
 public PilotSettings pilot;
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
 readonly Queue<ScopePoint> scope=new Queue<ScopePoint>();
 readonly Dictionary<string,int> emitted=new Dictionary<string,int>();
 int scopeBytes;
 PauseRules rules;
 void Capture(){
  var car=run.drive.car;
  var s=new ScopePoint{tick=run.tick,t=run.time,drive=run.command,measures=Measurements(),
   car=new ScopeCar{speed=car.speed,servo=car.servo,suction=car.suction,contact=car.contact},
   race=new ScopeRace{completed=run.judge.state.completed,penalty=run.judge.state.penalty}};
  foreach(var o in run.bank.latest){
   if(!o.valid)continue;
   var p=new ScopePort{id=o.id,kind=o.kind,seq=o.seq,time=o.time};
   if(o.kind=="camera"){
    if(o.pixels==null||(emitted.TryGetValue(o.id,out int last)&&last==o.seq))continue;
    emitted[o.id]=o.seq;
    Vision.Pack(o,false);p.image=o.image;p.width=o.width;p.height=o.height;s.bytes+=p.image.Length;
   }else if(o.kind=="imu"){
    p.aux=o.aux;p.data=o.data;
   }else if(o.kind=="tof"){
    double min=double.MaxValue;
    for(int j=0;j<o.data.Length&&j<o.quality.Length;j++)if(o.quality[j]==0&&o.data[j]>0)min=Math.Min(min,o.data[j]);
    if(min==double.MaxValue)continue;
    p.data=new[]{min};
   }else if((o.kind=="mag"||o.kind=="encoder"||o.kind=="photo")&&o.data.Length>0)p.data=new[]{o.data[0]};
   else continue;
   s.sensors.Add(p);
  }
  scope.Enqueue(s);scopeBytes+=s.bytes;
  while(scope.Count>96||scopeBytes>1250000)scopeBytes-=scope.Dequeue().bytes;
 }
 string id="",why="";
 double[] Measurements(){
  var p=run.pilot;
  if(run.cfg.mode=="demo")return new[]{run.controllerUs,p.proportional,p.integral,p.derivative};
  return new[]{run.controllerUs};
 }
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
  scope.Clear();emitted.Clear();scopeBytes=0;rules=null;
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
 void Drive(bool manualStep=false){
  run.Step();
  Capture();
  if(rules!=null&&!run.complete){
   string reason=rules.Evaluate(run);
   if(reason!=""){
     run.judge.Log(run.tick,"debug_break",reason);
     Stop("条件暂停 · "+reason);return;
   }
  }
  if(manualStep)Stop(run.complete?run.judge.state.finish:"step");
  else if(run.paused)Stop(run.complete?run.judge.state.finish:"debug_contact");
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
   case "pilot":
    Num.Require(run.cfg.mode=="demo"&&!run.complete&&req.pilot!=null,"Select the sensor pilot before tuning");
    run.pilot.Configure(req.pilot);
    run.judge.Log(run.tick,"debug_tune","pilot",Json.Put(req.pilot));
    break;
   case "parameter":
    Num.Require(id=="local-native"&&run.cfg.mode=="external"&&!run.complete,"Load a Keil target first");
    Num.Require(run.parameter==null&&run.bank.latest.Length<32,"Wait for the next controller tick");
    Num.Require(req.slot>=0&&req.slot<8,"Parameter slot out of range");
    Num.Finite(req.level,-1000000,1000000,"parameter value");
    run.parameter=new Observation{id="__nt",kind="parameter",status="edit",valid=true,fresh=true,
                                  seq=run.tick+1,data=new[]{(double)req.slot,req.level}};
    run.judge.Log(run.tick,"debug_tune","slot"+req.slot,req.level.ToString(System.Globalization.CultureInfo.InvariantCulture));
    break;
   case "breakpoints":
    Num.Require(run.paused,"Pause before editing conditions");
    if(req.breakpoints!=null)req.breakpoints.Arm(run);
    rules=req.breakpoints;
    break;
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
     Drive(true);break;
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
    r.measures=Measurements();
    if(req.op=="pilot"||req.op=="load")r.pilot=run.pilot.tuning;
    if(scope.Count>0)r.samples=scope.Where(s=>s.tick>req.offset&&s.tick<run.tick).ToArray();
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
