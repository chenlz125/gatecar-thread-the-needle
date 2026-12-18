using System;
using System.Collections.Generic;
using System.Linq;
namespace Needle {
public sealed class Sensor {
 public Device d;
 public Observation current;
 readonly Rand noise;
 readonly Optics scene;
 readonly Config cfg;
 public void ResizePal(int width){
   if(camera==null)return;
   Vision.ResizePal(current,width);
   foreach(var z in queue)Vision.ResizePal(z,width);
 }
 readonly Queue<Observation> queue=new Queue<Observation>();
 double next,prev,walk,envelope;
 int seq;
 bool level;
 V3 priorRate;
 long oldCount;
 public int samples,delivered,peak,attempts,lost;
 public Vision camera;
 public double period;
 public double Next {get{return next;}}
 public bool acousticConflict;
 public Sensor(Device spec,int seed,Config c,Optics optics){
  d=spec;scene=optics;cfg=c;
  // ID based seed: adding or removing a different device never changes this device's sequence.
  int s=seed;foreach(char ch in d.id)s=unchecked(s*16777619^ch);
  noise=new Rand(s);
  if(d.kind=="camera")camera=new Vision(c,d,scene,noise);
  period=1.0/(camera!=null&&!c.camera.Line?50:d.hz);
  next=period+(camera==null?d.phaseMs/1000:0);
  current=New(false,d.enabled?"waiting":"disabled");
 }
 Observation New(bool valid=true,string state="ok"){return new Observation{id=d.id,kind=d.kind,valid=valid,status=state};}
 double Bias(double time){return d.bias+d.drift*time+walk+(d.temp-25)*d.tempCoeff;}
 double Sample(double value,double time){return value*d.gain+Bias(time)+(d.noise==0?0:d.noise*noise.N());}
 public static int Quality(Hit h,Device dev){
  if(!h.Any)return 1;
  if(h.t<dev.near)return 2;
  if(h.t>dev.range)return 3;
  return 0;
 }
 Observation Magnetic(Mount m,Gate live,double time,double elapsed){
   var obs=New();
   double signed=live==null?0:live.Field(m.origin).Dot(m.axes.x)*1e6;
   if(d.demod)return Correlate(signed,time,elapsed);
   double microT=Math.Abs(signed);
   envelope+=(microT-envelope)*(1-Math.Exp(-elapsed/Math.Max(.00001,d.tau)));
   // A nominal rectifier/ADC gain of 1300 counts per microtesla. No ideal heading is transmitted.
   int adc=Num.Q(Sample(envelope*1300,time));
   obs.data=new[]{(double)adc,adc/1300.0/Math.Max(.01,d.gain)};
   obs.quality=new[]{adc==4095?1:0};obs.encoding="ADC12,uT";return obs;
 }
 // Rectangular 64-point aperture ending at the nominal sample timestamp.
 // Phase reference is common across coils. No yaw or gate coordinates are exposed.
 Observation Correlate(double projected,double time,double elapsed){
   const double hz=150000,rate=600000;
   const int n=64;
   double start=time-n/rate;
   double phase=2*Math.PI*(start*hz-Math.Floor(start*hz))+d.phaseDeg*Num.Rad;
   double gain=1300*d.gain,dc=0,amp=projected*gain;
   int saturated=0;
   var obs=New();var raw=obs.aux=new double[n+8];
   for(int i=0;i<n;i++){
     double level=2048+amp*Math.Cos(phase+i*Math.PI*.5)+Bias(time)+(d.noise>0?noise.N()*d.noise:0);
     double x=raw[i+8]=Num.Q(level);
     if(x==0||x==4095)saturated++;
     dc+=x;
   }
   dc/=n;
   double real=0,imag=0;
   for(int i=0;i<n;i++){
     double value=(raw[i+8]-dc)*2/n;
     real+=value*Math.Cos(i*Math.PI*.5);
     imag-=value*Math.Sin(i*Math.PI*.5);
   }
   double peak=Num.Hyp(real,imag);
   envelope+=(peak-envelope)*(1-Math.Exp(-elapsed/Math.Max(.00001,d.tau)));
   double adc=Num.Q(envelope);
   bool phaseOK=saturated==0&&peak>=Math.Max(2,4*d.noise/Math.Sqrt(n));
   obs.data=new[]{adc,adc/gain};
   obs.quality=new[]{saturated>0?1:0,phaseOK?0:1};
   raw[0]=hz;raw[1]=rate;raw[2]=start;raw[3]=dc;raw[4]=real;raw[5]=imag;
   raw[6]=phaseOK?Math.Atan2(imag,real)*Num.Deg:0;raw[7]=saturated;
   obs.encoding="ADC12,uT,DFT";return obs;
 }
 Observation Photo(Mount m,double time){
   double ambient=0,emitted=0;
   double k=Math.Tan(d.beam*.5*Num.Rad);
   for(int i=0;i<9;i++){
    double angle=i*Math.PI/4;
    V3 ray=i==0?m.axes.x:m.Ray(.74*k*Math.Cos(angle),.74*k*Math.Sin(angle));
    Hit hit=scene.Cast(m.origin,ray,d.range);
    double weight=i==0?.36:.08;
    if(hit.Any&&hit.t>=d.near){
      double response=hit.rho*Math.Sqrt(hit.cos);
      ambient+=cfg.light*420*weight*response;
      if(d.emitter)emitted+=weight*response*4700/(1+Num.Sq(hit.t/.115));
    }
   }
   double baseLine=cfg.light*85+ambient;
   double adc=Num.Q(Sample(baseLine+emitted,time));
   if(adc>=d.threshold+d.hysteresis*.5)level=true;
   else if(adc<=d.threshold-d.hysteresis*.5)level=false;
   var o=New();o.data=new[]{adc,level?1.0:0,Num.Q(Sample(baseLine,time))};
   o.encoding="ADC12,logic,ambient";o.quality=new[]{adc>=4095?1:0};return o;
 }
 public static readonly string[] Status={"ok","no_echo","blind","range","mixed","timeout","oblique","interference"};
 readonly Hit[] beamHits=new Hit[5];
 void TofLayer(Observation obs,int slot,Hit hit,int count,int q,double time){
   obs.quality[slot]=q;
   obs.data[slot]=q==0?Math.Max(1,Math.Round(Sample(hit.t*1000,time))):-1;
   obs.aux[slot]=q==0?Math.Round(1000*hit.rho*hit.cos*count/5):0;
 }
 Observation Tof(Mount m,double time){
  int n=d.zones,total=n*n*(d.dualReturn?2:1);
  double delta=Math.Tan(d.beam*Num.Rad*.5)*2/n;
  var obs=New();obs.width=obs.height=n;obs.encoding="mm";obs.data=new double[total];obs.quality=new int[total];obs.aux=new double[total];
  int good=0,second=0;
  for(int y=0;y<n;y++)for(int x=0;x<n;x++){
   int ix=y*n+x;
   double u=(x+.5-.5*n)*delta,v=(.5*n-y-.5)*delta;
   double lo=double.MaxValue,hi=-1;
   Hit chosen=new Hit();int count=0;
   for(int k=0;k<5;k++){
     double off=delta*.3;
     V3 ray=m.Ray(u+(k==1?-off:k==2?off:0),v+(k==3?-off:k==4?off:0));
     Hit hit=scene.Cast(m.origin,ray,10);
     if(k==0)chosen=hit;
     if(!hit.Any)continue;
     if(hit.t<lo){lo=hit.t;if(!chosen.Any)chosen=hit;}
     hi=Math.Max(hi,hit.t);beamHits[count++]=hit;
   }
   // Each sub-ray stops at its first visible surface. A second return cannot
   // see through an occluder covering the entire zone.
   double split=Math.Max(.045,.1*lo);
   bool mixed=count>1&&hi-lo>split;
   if(d.dualReturn){
     Hit other=new Hit();int farCount=0;
     if(mixed){
       Hit nearest=new Hit();
       for(int i=0;i<count;i++){
        Hit h=beamHits[i];
        if(h.t-lo>split){if(!other.Any||h.t<other.t)other=h;farCount++;}
        else if(!nearest.Any||h.t<nearest.t)nearest=h;
       }
       chosen=nearest;count-=farCount;
     }
     int s=Quality(other,d);
     TofLayer(obs,n*n+ix,other,farCount,s,time);
     if(s==0)second++;
   }
   int q=Quality(chosen,d);
   if(q==0&&d.rejectMixed&&(count<3||mixed))q=4;
   TofLayer(obs,ix,chosen,count,q,time);
   if(q==0)good++;
  }
  obs.valid=good+second>0;
  obs.status=!obs.valid?Status[obs.quality[n*n/2]]:good<n*n?"partial":"ok";
  return obs;
 }
 Observation Sonar(Mount m,double time){
   double tan=Math.Tan(.5*d.beam*Num.Rad),closest=double.MaxValue;
   Hit chosen=new Hit();bool offAxis=false;
   for(int ring=0;ring<=3;ring++){
     int count=Math.Max(1,ring*8);
     for(int k=0;k<count;k++){
      double a=k*2*Math.PI/count;
      Hit hit=scene.Cast(m.origin,ring==0?m.axes.x:m.Ray(tan*ring/3*Math.Cos(a),tan*ring/3*Math.Sin(a)),12);
      if(!hit.Any||hit.t>=closest)continue;
      if(hit.cos<.69){offAxis=true;continue;}
      closest=hit.t;chosen=hit;
     }
   }
   int q=Quality(chosen,d);
   if(q==3)q=5;
   if(acousticConflict)q=7;
   if(q==1&&offAxis)q=6;
   double mm=q==0?Math.Max(1,Sample(chosen.t*1000,time)):-1;
   double us=q==0?Math.Round(mm*2000/d.air):-1;
   var obs=New(q==0,Status[q]);
   obs.data=new[]{q==0?us*d.air/2000:-1,us};obs.encoding="mm,us";obs.quality=new[]{q};
   obs.aux=new[]{time,q==0?time+us*1e-6:time+2*d.range/d.air};
   return obs;
 }
 static V3 RotVel(Car car){
  double a=car.roll,p=car.pitch;
  return new V3(car.rollRate+car.w*Math.Sin(p),
   -car.pitchRate*Math.Cos(a)+car.w*Math.Cos(p)*Math.Sin(a),
   car.pitchRate*Math.Sin(a)+car.w*Math.Cos(p)*Math.Cos(a));
 }
 Observation Imu(Car car,double time,double dt){
   Basis mount=new Basis(d.yaw*Num.Rad,d.pitch*Num.Rad,d.roll*Num.Rad),tilt=new Basis(0,car.pitch,car.roll);
   V3 r=new V3(d.x-cfg.car.cg,d.y-cfg.car.cgy,d.z-cfg.car.cgz);
   V3 w=RotVel(car),alpha=(w-priorRate)*(1/Math.Max(.00001,dt));priorRate=w;
   V3 acc=tilt.Local(new V3(car.ax,car.ay,Num.G+car.az))+alpha.Cross(r)+w.Cross(w.Cross(r));
   V3 g=mount.Local(w)*Num.Deg,a=mount.Local(acc)*(1/Num.G);
   double[] data=d.gyroOnly?new[]{g.x,g.y,g.z}:new[]{g.x,g.y,g.z,a.x,a.y,a.z};
   int[] mask=new int[data.Length];
   for(int i=0;i<data.Length;i++){
    double max=i<3?d.range:d.accelG;
    double v=i<3?Sample(data[i],time):Sample(data[i]*1000,time)*.001;
    mask[i]=Math.Abs(v)>max?1:0;
    data[i]=Num.D(Num.Clip(v,-max,max));
   }
   var obs=New();obs.encoding=d.gyroOnly?"deg/s":"deg/s,g";
   if(d.accelOnly){
     data=new double[]{data[3],data[4],data[5]};mask=new int[]{mask[3],mask[4],mask[5]};
     obs.encoding="g";obs.aux=new double[]{2};
   }else if(d.magnetometer){
     // Configurable static world field, transformed into the actual sensor frame.
     // This is a flux density measurement, not a heading or a navigation solution.
     var worldAxes=new Basis(car.yaw,car.pitch,car.roll).Rot(mount);
     V3 mag=worldAxes.Local(new V3(d.earthX,d.earthY,d.earthZ))+new V3(d.hardX,d.hardY,d.hardZ);
     Array.Resize(ref data,9);Array.Resize(ref mask,9);
     double[] read={mag.x,mag.y,mag.z};
     for(int j=0;j<3;j++){
       double val=read[j]+(d.magNoise>0?noise.N()*d.magNoise:0);
       mask[j+6]=Math.Abs(val)>d.magLimit?1:0;
       data[j+6]=Num.D(Num.Clip(val,-d.magLimit,d.magLimit));
     }
     obs.encoding="deg/s,g,uT";obs.aux=new double[]{9};
   }
   obs.data=data;obs.quality=mask;return obs;
 }
 long shaft,code;
 double lastEncoderTime;
 // Thin a signed train of observed edges. Bound work for extreme ratios and long gaps.
 long Kept(long delta){
   if(delta==0||d.missRate<=0)return delta;
   if(d.missRate>=1)return 0;
   long size=Math.Abs(delta),kept=0;
   if(size<=256){
     for(int j=0;j<size;j++)if(noise.Unit()>=d.missRate)kept++;
   }else{
     double mean=size*(1-d.missRate),sd=Math.Sqrt(mean*d.missRate);
     kept=(long)Math.Round(Num.Clip(mean+sd*noise.N(),0,size));
   }
   return Math.Sign(delta)*kept;
 }
 Observation Encoder(Car car,double time,double dt){
  Wheel w=car.wheels[2+d.side];
  double scale=d.counts*d.ratio/(2*Math.PI);
  long measure=(long)Math.Round(Sample(w.theta*scale,time));
  long inc=measure-shaft;
  shaft=measure;
  int dir;
  double a=0,b=0;
  if(d.decoder==3){
    long next=(measure%d.counts+d.counts)%d.counts;
    bool hold=d.missRate>0&&noise.Unit()<d.missRate;
    if(hold)next=code;
    inc=next-code;code=next;
    if(2*inc>d.counts)inc-=d.counts;else if(2*inc < -d.counts)inc+=d.counts;
    a=code;b=code*360.0/d.counts;
  }else inc=Kept(inc);
  if(d.decoder==2)inc=Math.Abs(inc);
  dir=d.decoder==2?0:Math.Sign(inc);
  oldCount+=inc;
  if(d.decoder==0){
   // Phase of the decoded (post-loss) counter, Gray sequence 00,01,11,10.
   int p=(int)(oldCount&3),gray=p^(p>>1);
   a=gray>>1;b=gray&1;
  }else if(d.decoder!=3){a=Math.Abs(inc);b=dir;}
  double span=Math.Max(1e-8,time-lastEncoderTime);lastEncoderTime=time;
  var obs=New();obs.data=new[]{(double)oldCount,inc,dir,Num.D(inc/(scale*span))};
  obs.aux=new[]{(double)d.decoder,a,b};
  obs.encoding="pulse,delta,sign,rad/s";return obs;
 }
 void Stale(string why){
   current.fresh=false;current.valid=false;current.status=why;
 }
 public void Change(string state){
   Num.Require(new[]{"ok","freeze","offline","drop","unlock","disabled","bias","noise","delay","lost_field"}.Contains(state),"Unknown failure mode");
   queue.Clear();if(camera!=null)camera.Reset();
   d.fault=state;
   if(state=="disabled"){d.enabled=false;current=New(false,state);return;}
   d.enabled=!(cfg.policy.competition&&d.kind=="encoder");
   if(!d.enabled){current=New(false,"disabled");return;}
   if(state=="offline"||state=="freeze"||state=="unlock"||state=="lost_field")Stale(state);
   else if(state=="ok")Stale("recovering");
 }
 public void Tick(Car car,Gate gate,int tick){
   double now=tick*Num.DT;
   current.fresh=false;
   current.age=Math.Max(0,(int)Math.Round((now-current.time)*1000));
   if(now+1e-10>=next){
    double t=next;next+=period;
    double dt=t-prev;prev=t;
    if(!d.enabled)return;
    attempts++;
    if(d.fault=="offline"||d.fault=="freeze"||d.fault=="unlock"||d.fault=="lost_field"||d.fault=="drop"||(d.dropout>0&&noise.Unit()<d.dropout)){
      lost++;queue.Clear();
      if(camera!=null)camera.Acquire(car,t,cfg.light,0,true);
      Stale(d.fault=="ok"?"drop":d.fault);return;
    }
    if(d.walk>0)walk+=d.walk*Math.Sqrt(dt)*noise.N();
    double b=d.bias,n=d.noise;
    if(d.fault=="bias")d.bias+=d.kind=="imu"?2:30;
    if(d.fault=="noise")d.noise+=d.kind=="imu"?.8:12;
    Observation z=null;
    try{
     Mount m=scene.Prepare(car,cfg.car,d,t-now);
     switch(d.kind){
      case "mag":z=Magnetic(m,gate,t,dt);break;
      case "camera":z=camera.Acquire(car,t,cfg.light,Bias(t)-d.bias,false);break;
      case "photo":z=Photo(m,t);break;
      case "tof":z=Tof(m,t);break;
      case "sonar":z=Sonar(m,t);break;
      case "imu":z=Imu(car,t,dt);break;
      case "encoder":z=Encoder(car,t,dt);break;
     }
    }finally{d.bias=b;d.noise=n;}
    if(z!=null){
      samples++;z.id=d.id;z.kind=d.kind;z.seq=++seq;z.time=Num.D(t);
      double delay=d.delayMs*.001+(d.fault=="delay"?.085:0);
      if(camera!=null&&cfg.camera.Line)delay=Math.Max(delay,cfg.camera.ReadClocks/cfg.camera.clockHz);
      if(d.kind=="sonar")delay=Math.Max(delay,z.aux[1]-t);
      z.delivered=t+delay;
      queue.Enqueue(z);peak=Math.Max(peak,queue.Count);
      if(queue.Count>128)throw new InvalidOperationException("Sensor backlog "+d.id);
    }
   }
   while(queue.Count>0&&queue.Peek().delivered<=now+1e-10){
    current=queue.Dequeue();current.delivered=Num.D(now);
    current.age=(int)Math.Round((now-current.time)*1000);current.fresh=true;delivered++;
   }
 }
}
public sealed class Bank {
 public readonly Sensor[] ports;
 public readonly Optics scene;
 public readonly Observation[] latest;
 readonly Sensor[] acoustics;
 public Bank(Config cfg,Field field){
  scene=new Optics(field);
  ports=cfg.devices.Select(t=>new Sensor(t,cfg.policy.seed,cfg,scene)).ToArray();
  latest=ports.Select(s=>s.current).ToArray();
  acoustics=ports.Where(s=>s.d.kind=="sonar").ToArray();
 }
 public void Tick(Car car,Gate gate,int tick){
  scene.Remember(car);
  // A conservative neighbour-pulse model. Compare actual trigger times against the
  // worst-case flight interval, accounting for staggered phases and transducer direction.
  for(int i=0;i<acoustics.Length;i++){
    var a=acoustics[i];a.acousticConflict=false;
    if(!a.d.enabled||!a.d.acousticGuard||a.Next>tick*Num.DT+1e-10)continue;
    for(int j=0;j<acoustics.Length;j++){
      var b=acoustics[j];
      if(i==j||!b.d.enabled||b.d.fault=="offline"||b.d.fault=="disabled")continue;
      if(Math.Cos(Num.Rad*(a.d.yaw-b.d.yaw))<.65||Math.Abs(a.d.pitch-b.d.pitch)>55)continue;
      double t=a.Next,at=b.Next;
      if(at<t-1e-10)at+=b.period;
      double guard=2*Math.Max(a.d.range/a.d.air,b.d.range/b.d.air);
      if(Math.Abs(at-t)<guard||at-b.period>=b.period+b.d.phaseMs*.001-1e-10&&t-(at-b.period)<guard){
        a.acousticConflict=true;break;
      }
    }
  }
  for(int i=0;i<ports.Length;i++){
   var dev=ports[i];dev.Tick(car,gate,tick);latest[i]=dev.current;
  }
 }
 public void Fault(string id,string kind){
  int i=Array.FindIndex(ports,x=>x.d.id==id);Num.Require(i>=0,"Unknown input "+id);
  if(ports[i].d.kind=="camera"&&kind!="disabled"){
    int active=0;
    foreach(var p in ports)if(p!=ports[i]&&p.d.kind=="camera"&&p.d.enabled)active++;
    Num.Require(active<2,"At most two active image sources");
  }
  ports[i].Change(kind);latest[i]=ports[i].current;
 }
}
}
