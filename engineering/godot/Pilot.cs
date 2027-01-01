using System;
namespace Needle {
[Serializable] public sealed class PilotSettings {
 public double kp=5,ki=0,kd=0,gyro=.043,vision=5.5,trim=0,limit=1.3,cruise=.34,fan=.20;
 public void Check(){
  Num.Finite(kp,-90,90,"kp");Num.Finite(ki,-60,60,"ki");Num.Finite(kd,-5,5,"kd");
  Num.Finite(gyro,-1,1,"gyro");Num.Finite(vision,-60,60,"vision");
  Num.Finite(trim,-15,15,"trim");Num.Finite(limit,0,45,"limit");
  Num.Finite(cruise,0,8,"cruise");Num.Finite(fan,0,1,"fan");
 }
}
// Example controller. Its only arguments are delivered observations and elapsed time.
// A low-speed course for testing acquisition, obstacle avoidance and ablations.
public sealed class Pilot {
 public PilotSettings tuning=new PilotSettings();
 double sum,change,prior;
 bool primed;
 public double proportional,integral,derivative;
 public void Configure(PilotSettings next){
   next.Check();
   tuning=next;primed=false;
   sum=change=proportional=integral=derivative=0;
 }
 double Regulate(double error,bool available){
   // Run.Control calls the example controller once per two 5 ms physics steps.
   var k=tuning;
   double dt=2*Num.DT;
   if(!available){sum=change=0;primed=false;}
   if(primed)change+=dt/(.025+dt)*((error-prior)/dt-change);
   prior=error;primed=available;
   proportional=error*k.kp;
   derivative=k.kd*change;
   double increment=available?dt*error*k.ki:0;
   double predicted=proportional+sum+increment+derivative;
   if(Math.Abs(predicted)<=k.limit||predicted*increment<0)
      sum=Num.Clip(sum+increment,-k.limit,k.limit);
   integral=sum;
   return Num.Clip(proportional+integral+derivative,-k.limit,k.limit);
 }
 public static double VisionError(Observation o,out double blocked){
  blocked=0;
  if(o==null||!o.valid||o.pixels==null||o.width<20)return 0;
  int mid=o.width/2,offset=o.height/2*o.width,F=0;
  int l=0,r=0,lh=0,rh=0;
  for(int j=0;j<mid;j++){
    int a=o.pixels[offset+j],b=o.pixels[offset+o.width-1-j];
    // Both posts and the door channels are pale. Use bilateral transitions away
    // from the optical centre and measured blockage in the central crop.
    if(j<mid*.84&&a>=148)l=mid-j;
    if(j<mid*.84&&b>=148)r=mid-j;
    if(j>mid*.84){
      if(a>=160)lh++;
      if(b>=160)rh++;
      F++;
    }
  }
  blocked=(lh+rh)/(double)Math.Max(1,F*2);
  if(blocked>.25)return rh>lh?.8:-.8;
  if(l==0||r==0||Math.Max(l,r)>Math.Min(l,r)*1.65)return 0;
  return Num.Clip((l-r)/(double)Math.Max(1,l+r),-1,1);
 }
 public Input Control(Observation[] sensors,double elapsed) {
   double left=0,right=0,orth=0,gyro=0,nearest=5,echo=5,photo=0,speed=0;
   int wheels=0;
   Observation eye=null;
   foreach(var z in sensors){
    if(!z.valid||z.data==null||z.data.Length==0||z.age>250)continue;
    switch(z.kind){
     case "mag":
       if(z.id=="coilL")left=z.data[0];else if(z.id=="coilR")right=z.data[0];else orth=Math.Max(orth,z.data[0]);
       break;
     case "camera":if(eye==null)eye=z;break;
     case "imu":
       if(z.aux.Length==0||z.aux[0]!=2)gyro=z.data[2];
       break;
     case "photo":photo=Math.Max(photo,z.data[0]);break;
     case "tof":
       int n=z.width;
       for(int i=0;i<z.data.Length;i++){
        if(i/n>=(n+1)/2||Math.Abs(i%n-(n-1)*.5)>Math.Max(.5,n*.18))continue;
        if(z.quality[i]==0&&z.data[i]>0)nearest=Math.Min(nearest,z.data[i]*.001);
       }break;
     case "sonar":if(z.data[0]>0)echo=Math.Min(echo,z.data[0]*.001);break;
     case "encoder":speed+=z.data[3]*.016;wheels++;break;
    }
   }
   if(elapsed<.08)return new Input(0,0,tuning.fan);
   double blocked;
   double offset=VisionError(eye,out blocked);
   double aim=(left-right)/Math.Max(100,(left+right));
   double v=eye==null?tuning.cruise*(.175/.34):tuning.cruise;
   // Range-limited braking is separate from the vision steering cue.
   v*=1-.6*Num.Clip((.255-nearest)/.19,0,1);
   v*=1-.43*Num.Clip((.22-echo)/.16,0,1);
   v*=1-.66*Num.Clip((photo-620)/2000,0,1);
   v*=1-.06*Num.Clip(orth/2200,0,1);
   if(blocked>.25)v*=.66;
   if(wheels>0)v+=Num.Clip((v-speed/wheels)*.19,-.06,.06);
   double delta=Num.Clip(tuning.trim+offset*(blocked>.25?31:tuning.vision)+Regulate(aim,left+right>=100)-gyro*tuning.gyro,-30,30);
   return new Input(Num.D(tuning.cruise==0?0:Num.Clip(v,0,8)),Num.D(delta),tuning.fan);
 }
}
public sealed class Run:IDisposable {
 public Config cfg;
 public Field field;
 public Drive drive;
 public Referee judge;
 public Bank bank;
 public Pilot pilot;
 public IWorld world;
 public int tick,decisions;
 public double controllerUs=-1;
 public Observation parameter;
 public Input requested=new Input(),command=new Input();
 public bool paused=true;
 public bool complete {get{return judge.state.ended;}}
 public double time {get{return tick*Num.DT;}}
 public Func<Observation[],int,Input> controller;
 int[] seen;
 bool[] freshness;
 public Action<Run> record;
 public Run(Config config,IWorld engine){
   cfg=config;cfg.Check();world=engine;
   field=new Field(cfg.map);
   foreach(var gate in field.gates){gate.ampTurns=cfg.physics.ampTurns;gate.Finish(cfg.policy.frameTone);}
   judge=new Referee(cfg,field);
   bank=new Bank(cfg,field);drive=new Drive(cfg,field,world);
   judge.Prime(drive.car);
   bank.scene.Remember(drive.car);
   pilot=new Pilot();seen=new int[bank.latest.Length];freshness=new bool[seen.Length];
 }
 public void Step(){
   if(complete)return;
   // A controller must be able to receive every 200 Hz CCD line. Other inputs are held for 10 ms.
   controllerUs=-1;
   if(cfg.mode=="external"||tick%2==0){
    long start=System.Diagnostics.Stopwatch.GetTimestamp();
    decisions++;
    if(cfg.mode=="demo")command=pilot.Control(bank.latest,time);
    else if(cfg.mode=="external"){
      Num.Require(controller!=null,"No controller connected");
      for(int i=0;i<seen.Length;i++){
       Observation o=bank.latest[i];freshness[i]=o.fresh;o.fresh=o.seq>seen[i];seen[i]=o.seq;
      }
      try{
        var inputs=bank.latest;
        if(parameter!=null){
          // A transient record is consumed by the opt-in Keil adapter before
          // the application reads its sensors. Never add it to the sensor bank.
          inputs=new Observation[bank.latest.Length+1];
          bank.latest.CopyTo(inputs,0);
          inputs[bank.latest.Length]=parameter;
          parameter=null;
        }
        command=controller(inputs,tick);command.Check();
      }
      finally{for(int i=0;i<seen.Length;i++)bank.latest[i].fresh=freshness[i];}
    }else command=requested;
    if(cfg.mode!="manual")controllerUs=(System.Diagnostics.Stopwatch.GetTimestamp()-start)*(1000000.0/System.Diagnostics.Stopwatch.Frequency);
   }
   drive.Step(command);tick++;
   judge.TickPower(tick);
   bank.Tick(drive.car,judge.Live,tick);
   judge.Judge(tick,drive.car);
   if(!complete&&tick>=cfg.maxSeconds*200)judge.End(tick,"timeout");
   if(complete||(cfg.policy.stopOnContact&&drive.car.contact!=0))paused=true;
   if(record!=null)record(this);
 }
 public Frame Snapshot(int since=-1,bool full=false,bool images=true) {
   if(images)foreach(var v in bank.latest)if(v.kind=="camera")Vision.Pack(v,full);
   var logs=judge.history;
   int i=0;
   if(since>=0)while(i<logs.Count&&logs[i].tick<=since)i++;
   return new Frame{tick=tick,t=time,index=logs.Count,car=drive.car,posts=field.posts,drive=command,
    race=judge.state,sensors=bank.latest,events=i>=logs.Count?new Signal[0]:logs.GetRange(i,logs.Count-i).ToArray(),
    engine=world.Name,control=cfg.mode};
 }
 public void Dispose(){world.Dispose();}
}
}
