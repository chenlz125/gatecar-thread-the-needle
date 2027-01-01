// NeedleMini | SI internally, degrees in public configuration, 5 ms simulation clock.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using System.Linq;
namespace Needle {
public static class Num {
 public const double DT=.005,Rad=Math.PI/180,Deg=180/Math.PI,G=9.80665;
 public static double Clip(double a,double lo,double hi){return Math.Max(lo,Math.Min(hi,a));}
 public static double Finite(double a,double lo,double hi,string what) {
  if(double.IsNaN(a)||double.IsInfinity(a)||a<lo||a>hi)throw new ArgumentException(what+" out of range ["+lo+","+hi+"]");
  return a;
 }
 public static double Move(double x,double y,double max){return x+Clip(y-x,-max,max);}
 public static double Smooth(double v,double set,double tau){return v+(set-v)*(1-Math.Exp(-DT/Math.Max(.0001,tau)));}
 public static double Wrap(double a){return Math.Atan2(Math.Sin(a),Math.Cos(a));}
 public static double Hyp(double a,double b){return Math.Sqrt(a*a+b*b);}
 public static double Sq(double a){return a*a;}
 public static double Dot(double x,double y,double u,double v){return x*u+y*v;}
 public static int Q(double a,int max=4095){return (int)Math.Round(Clip(a,0,max));}
 // Keep exact replay parity across binary and JSON including negative values rounded to zero.
 public static double D(double x){double r=Math.Round(x,7);return r==0?0:r;}
 public static void Require(bool cond,string why){if(!cond)throw new ArgumentException(why);}
}
[Serializable] public struct V2 {
 public double x,y;
 public V2(double a,double b){x=a;y=b;}
 public double Len {get{return Math.Sqrt(x*x+y*y);}}
 public double Dot(V2 b){return x*b.x+y*b.y;}
 public double Cross(V2 b){return x*b.y-y*b.x;}
 public V2 P {get{return new V2(-y,x);}}
 public V2 Unit {get{double l=Len;return l>1e-12?this*(1/l):new V2(1,0);}}
 public V2 Rot(double a){double c=Math.Cos(a),s=Math.Sin(a);return new V2(c*x-s*y,s*x+c*y);}
 public V2 Local(V2 f){return new V2(Dot(f),f.Cross(this));}
 public V2 Global(V2 f){return new V2(x*f.x-y*f.y,y*f.x+x*f.y);}
 public static V2 Dir(double a){return new V2(Math.Cos(a),Math.Sin(a));}
 public static V2 operator +(V2 a,V2 b){return new V2(a.x+b.x,a.y+b.y);}
 public static V2 operator -(V2 a,V2 b){return new V2(a.x-b.x,a.y-b.y);}
 public static V2 operator *(V2 a,double k){return new V2(a.x*k,a.y*k);}
}
[Serializable] public struct V3 {
 public double x,y,z;
 public V3(double a,double b,double c){x=a;y=b;z=c;}
 public double Dot(V3 b){return x*b.x+y*b.y+z*b.z;}
 public V3 Cross(V3 b){return new V3(y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x);}
 public double Len {get{return Math.Sqrt(x*x+y*y+z*z);}}
 public V3 Unit {get{return this*(1/Math.Max(1e-12,Len));}}
 public V2 XY {get{return new V2(x,y);}}
 public static V3 operator +(V3 a,V3 b){return new V3(a.x+b.x,a.y+b.y,a.z+b.z);}
 public static V3 operator -(V3 a,V3 b){return new V3(a.x-b.x,a.y-b.y,a.z-b.z);}
 public static V3 operator *(V3 a,double k){return new V3(a.x*k,a.y*k,a.z*k);}
}
public class Rand {
 uint seed;
 public Rand(int value){seed=(uint)value+0x8ae25c2d;}
 public double Unit(){uint s=seed; s^=s<<13; s^=s>>17; s^=s<<5;seed=s;return s/4294967296.0;}
 public double N(){return (Unit()+Unit()+Unit()+Unit()-2)*1.732050807568877;}
 public int Get(int count){return (int)(Unit()*count);}
}
[Serializable] public class Element {
 public string id="",type="";
 public double x,y,angle,width,height,length,radius,pitch,leanDeg;
 public V2 Pos {get{return new V2(x,y);}}
 public V2 F {get{return V2.Dir(angle*Num.Rad);}}
}
[Serializable] public class Course {
 public string name="",environment="";
 public double width,height;
 public Element[] objects;
 public void Check(){
  Num.Require(environment=="open_field","An open_field map is required");
  Num.Finite(width,2,4,"width");Num.Finite(height,2,4,"height");
  Num.Require(objects!=null&&objects.Length<=96,"At most 96 objects");
  var ids=new HashSet<string>(); int starts=0,gates=0;
  foreach(Element e in objects){
   Num.Require(e!=null&&!string.IsNullOrEmpty(e.id)&&e.id.Length<=80&&ids.Add(e.id),"Check object IDs");
   Num.Finite(e.x,0,width,e.id);Num.Finite(e.y,0,height,e.id); Num.Finite(e.angle,-360,360,"angle");
   switch(e.type){
    case "start":starts++;break;
    case "gate":gates++;Num.Finite(e.width,.24,1.5,"gate");Num.Finite(e.height,.14,1,"gate"); break;
    case "cylinder":Num.Finite(e.leanDeg,0,90,"initial lean");Num.Finite(e.radius,.02,.3,"radius");Num.Finite(e.height,.03,.6,"height");break;
    case "bump":Num.Finite(e.radius,.035,.7,"radius");Num.Finite(e.height,.001,.09,"height");break;
    case "grid":Num.Finite(e.length,.05,4,"length");Num.Finite(e.width,.05,4,"width");Num.Finite(e.pitch,.002,.05,"pitch");break;
    default:throw new ArgumentException("Unknown object "+e.type);
   }
  }
  Num.Require(starts==1&&gates>=1,"Exactly one start and at least one gate required");
 }
}
[Serializable] public class Pad {
 public double x,y,z,l,w,h;
 public int pivot;
 public V2 Point(BodySpec body,Car c){
   if(pivot==0)return new V2(x-body.cg,y-body.cgy);
   V2 k=new V2(body.axle,body.k*.5*pivot);
   return k+(new V2(x,y)-k).Rot(c.wheels[pivot>0?0:1].angle)-new V2(body.cg,body.cgy);
 }
 public void Check(){
  foreach(double a in new[]{x,y,z})Num.Finite(a,-.5,.5,"contact origin");
  foreach(double a in new[]{l,w,h})Num.Finite(a,.0001,.5,"contact envelope");
  Num.Finite(pivot,-1,1,"pivot");
 }
}
[Serializable] public class BodySpec {
 public Pad[] pads=new Pad[0];
 public string name="NeedleMini",source="",revision="A";
 public double mass=.25785,ix=.00037,iy=.0005,iz=.00063,cg=.044,cgy=0,cgz=.028,axle=.088,track=.102,k=.084,r=.016,tread=.012;
 public double rigTilt,deck;
 public double Deck {get{return deck>0?deck:clearance;}}
 public double xmin=-.020,xmax=.116,width=.1264,height=.080,clearance=.009,limit=32,arm=.016,toe=.0093;
 public void Check(){
  if(pads==null)pads=new Pad[0];Num.Require(pads.Length<=72,"Collision components");foreach(var p in pads)p.Check();
  Num.Finite(mass,.04,5,"mass");Num.Finite(ix,1e-6,.2,"Ix");Num.Finite(iy,1e-6,.2,"Iy");Num.Finite(iz,1e-6,.2,"Iz");
  Num.Finite(axle,.035,.25,"axle"); Num.Finite(cg,.005,axle-.005,"cg"); Num.Finite(cgy,-.025,.025,"centroid"); Num.Finite(cgz,.002,.15,"centroid");
  Num.Finite(track,.04,.26,"track");Num.Finite(k,.03,track,"pivot spacing");Num.Finite(r,.006,.065,"tire radius");Num.Finite(tread,.002,.05,"tire width"); Num.Finite(limit,5,46,"steering limit");
  Num.Finite(xmin,-.12,0,"rear");Num.Finite(xmax,axle,.38,"front");Num.Finite(width,.035,.38,"width"); Num.Finite(height,.012,.5,"height");
  Num.Finite(clearance,0,.04,"clearance"); Num.Finite(deck,0,.04,"deck");
  if(revision=="C"){
    Num.Finite(rigTilt,-5,5,"camera tilt");
    Num.Require(rigTilt*2==Math.Round(rigTilt*2)&&deck==.009,"Mount spacing or deck height");
    Num.Finite(clearance,.0085,.010,"inlet");
  }
  Num.Finite(arm,.003,.05,"arm");Num.Finite(toe,.0001,k*.35,"arm inset");
 }
}
[Serializable] public class PhysicsSpec {
 public const double SpeedLimit=8, FanLimit=25;
 public string driveAxle="rear";
 public double ampTurns=5;
 public double zeroDeg=0,leftGain=1,rightGain=1,rollRadius=0;
 public double mu=1.05,meshMu=.63,meshLeak=.84,fanN=25,fanTau=.11,servoRate=420,servoTau=.052,deadDeg=.45;
 public double motorTau=.082,vmax=1.5,torque=.017,rolling=.035,corner=4.2,postKg=.085,postMu=.37,bounce=.12,postDamp=1.0,postRoll=.018;
 public void Check(){
  Num.Finite(mu,.05,3,"mu");Num.Finite(meshMu,.05,1.5,"grid");Num.Finite(meshLeak,0,1,"leak");Num.Finite(fanN,0,FanLimit,"fan");
  Num.Finite(fanTau,.005,2,"fan tau");Num.Finite(servoRate,10,1500,"servo");Num.Finite(servoTau,.005,1,"lag");
  Num.Finite(ampTurns,0,100,"gate excitation");
  Num.Finite(zeroDeg,-6,6,"center");Num.Finite(leftGain,.5,1.5,"left gain");Num.Finite(rightGain,.5,1.5,"right gain");
  Num.Require(driveAxle=="rear"||driveAxle=="all","Front steering with rear or all-wheel drive");
  if(rollRadius!=0)Num.Finite(rollRadius,.006,.065,"rolling radius");
  Num.Finite(deadDeg,0,6,"dead");Num.Finite(motorTau,.005,2,"motor tau");Num.Finite(vmax,.2,SpeedLimit,"speed");
  Num.Finite(torque,.001,.12,"motor torque");Num.Finite(rolling,0,.4,"rolling");Num.Finite(corner,.2,20,"cornering");
  Num.Finite(postKg,.01,2,"cylinder mass");Num.Finite(postMu,0,2,"friction");Num.Finite(bounce,0,.9,"restitution");Num.Finite(postDamp,0,10,"damping");Num.Finite(postRoll,0,.3,"rolling resistance");
 }
}
[Serializable] public class CameraSpec {
 public string kind="CCD_LINE";
 public double clockHz=1000000,driveHz=2000000,ppm=50,exposure=1,contrast=1,blur=1,distort=-.045,fov=82;
 public bool rgb=false,shortLine=false;
 public int palWidth=320;
 public int ReadClocks {get{return shortLine?129:1546;}}
 public double Integration {get{return shortLine?.005-18/clockHz:.001*exposure;}}
 public bool Line {get{return kind=="CCD_LINE";}}
 public static bool ClockOK(double v,double tol) {return v>0&&tol>=0&&v*(1+tol/1000000.0)<=30000000.0;}
 public void Check(){
  Num.Require(Line||kind=="ANALOG_VIDEO","Camera mode");
  Num.Finite(ppm,0,10000,"tolerance");
  Num.Require(ClockOK(clockHz,ppm)&&ClockOK(driveHz,ppm),"Image acquisition exceeds 30 MHz including clock tolerance");
  if(shortLine){
    Num.Require(Line,"The 128-pixel array requires line mode");
    Num.Require(Math.Abs(driveHz-clockHz)<.00001&&clockHz*(1+ppm*1e-6)<=8e6&&clockHz*(1-ppm*1e-6)>=5000,"TSL1401 clock ratio or rating");
    Num.Require(129/(clockHz*(1-ppm*1e-6))+.000020<=.005,"TSL1401 readout exceeds 5ms");
  }else if(Line){
    Num.Finite(clockHz,.2e6,2e6,"CCD data rate");
    Num.Require(clockHz*(1+ppm*1e-6)<=2e6 && driveHz*(1+ppm*1e-6)<=4e6 && Math.Abs(driveHz-2*clockHz)<.00001,"CCD clock ratio or rating");
    Num.Require(1600/(clockHz*(1-ppm*1e-6))<=.005,"Readout, including dummy pixels, exceeds 5 ms");
  }else{
    Num.Finite(ppm,0,50,"PAL reference ppm");
    Num.Require(palWidth==80||palWidth==160||palWidth==320,"PAL output width must be 80, 160 or 320");
    Num.Require(clockHz==27e6&&driveHz==27e6,"PAL sample clock must be 27 MHz for this profile");
  }
  Num.Finite(exposure,.1,5,"exposure");Num.Finite(contrast,.15,4,"contrast");Num.Finite(distort,-.35,.35,"distortion");
  Num.Finite(blur,0,1,"motion blur");Num.Finite(fov,25,135,"FOV");
 }
}
[Serializable] public class Device {
 public string id="",kind="",fault="ok";
 public bool enabled=true;
 public double x,y,z,yaw,pitch,roll,hz,delayMs,bias,noise,drift,gain=1,dropout,range=4,near=.025,beam=26;
 public int zones=8,threshold=1250,hysteresis=110,counts=512;
 public double air=343.2,accelG=16,walk=0,temp=25,tempCoeff=0,tau=.012,phaseMs=0;
 public bool emitter=true,gyroOnly=false,rejectMixed=false,acousticGuard=true;
 public int side=0;
 public int decoder=0; // 0 quadrature, 1 pulse+direction, 2 single Hall, 3 single-turn magnetic
 public double ratio=1,missRate=0;
 public bool demod=false;
 public double phaseDeg=0;
 public bool dualReturn=false,accelOnly=false,magnetometer=false;
 public double earthX=24,earthY=0,earthZ=-42,magLimit=1200,magNoise=.1;
 public double hardX=0,hardY=0,hardZ=0;
 public void Check(CameraSpec cam){
  Num.Require(" mag camera photo tof imu sonar encoder ".Contains(" "+kind+" ")&&!kind.Contains(" ")&&kind.Length>0,"device kind");
  Num.Require(id!=null&&id.Length>0&&id.Length<=48&&id!="__proto__"&&id.All(c=>(c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'),"device id");
  Num.Require(new[]{"ok","freeze","offline","drop","unlock","disabled","bias","noise","delay","lost_field"}.Contains(fault),"device failure mode");
  foreach(double m in new[]{x,y,z})Num.Finite(m,-.5,.5,"position");
  foreach(double m in new[]{yaw,pitch,roll})Num.Finite(m,-360,360,"rotation");
  Num.Finite(hz,1,kind=="tof"?(zones==8?15:60):200,"frequency");
  if(kind=="camera")Num.Require(hz==(cam.Line?200:25),"camera rate");
  Num.Finite(delayMs,0,500,"delay");Num.Finite(gain,.01,100,"gain");
  Num.Finite(noise,0,500,"noise");Num.Finite(drift,-100,100,"drift");Num.Finite(bias,-5000,5000,"bias");Num.Finite(dropout,0,1,"dropout");
  Num.Finite(range,.02,10000,"range");Num.Finite(near,0,range,"blind zone");Num.Finite(beam,1,150,"beam");
  Num.Require(zones==1||zones==4||zones==8,"tof zones");Num.Finite(air,300,380,"speed of sound");
  Num.Finite(tau,0,1,"time constant");Num.Finite(walk,0,100,"random walk");Num.Finite(temp,-50,130,"temperature");
  Num.Finite(tempCoeff,-50,50,"temp. coefficient");Num.Finite(accelG,1,100,"accelerometer range");Num.Finite(phaseMs,0,1000,"phase");Num.Finite(side,0,1,"wheel side");
  Num.Finite(threshold,0,4095,"threshold");Num.Finite(hysteresis,0,4095,"hysteresis");Num.Finite(counts,1,100000,"CPR");
  Num.Finite(decoder,0,3,"encoder interface");Num.Finite(ratio,.01,200,"shaft ratio");Num.Finite(missRate,0,1,"miss rate");
  Num.Finite(phaseDeg,-360,360,"receiver phase");
  Num.Require((gyroOnly?1:0)+(accelOnly?1:0)+(magnetometer?1:0)<=1,"Inertial modes are exclusive");
  if(magnetometer){
   foreach(double flux in new double[]{earthX,earthY,earthZ,hardX,hardY,hardZ})Num.Finite(flux,-5000,5000,"magnetic field");
   Num.Finite(magNoise,0,100,"magnetometer noise");Num.Finite(magLimit,1,5000,"magnetometer range");
  }
  Num.Require(!(dualReturn&&rejectMixed),"Choose either dual returns or mixed rejection");
  if(kind=="encoder"&&decoder==3)Num.Require(counts>=4,"Magnetic readout needs at least four codes");
 }
}
[Serializable] public class Policy {
 public bool legacy=false,training=false,competition=false,stopOnContact=false;
 public int seed=11,first=-1;
 // Old projects without a schedule keep their single-pass practice mode.
 public string routeMode="practice",frameTone="white";
 public string[][] routes=Array.Empty<string[]>();
 public bool interruptions=true;
 public int visits;
 public double beamMm=10;
 public bool Draw {get{return routeMode=="draw";}}
 public double minSwitch=3,maxSwitch=7,blackout=.25,hold=.25,downMin=.5,downMax=2.5;
 public void Check(){
  Num.Require(frameTone=="white"||frameTone=="gray"||frameTone=="sand","Frame tone");
  Num.Require(routeMode=="draw"||routeMode=="practice","Unknown route mode");
  Num.Require(!(legacy&&Draw),"R22 heats use the current penalty rules");
  Num.Require(!(legacy&&competition),"Legacy penalties cannot be used with the competition preset");
  Num.Finite(minSwitch,.5,60,"switch");Num.Finite(maxSwitch,minSwitch,120,"switch");
  Num.Finite(hold,0,1,"hold");Num.Finite(blackout,0,1,"blackout");
  Num.Finite(downMin,.5,2.5,"blackout seconds");Num.Finite(downMax,downMin,2.5,"blackout seconds");
 }
}
[Serializable] public class Config {
 public Course map; public BodySpec car; public PhysicsSpec physics;
 public Policy policy; public CameraSpec camera;public Device[] devices;
 public double light=1;
 public string mode="manual"; public int maxSeconds=180;
 public void Check(){
  map.Check();car.Check();physics.Check();camera.Check();policy.Check();
  if(policy.Draw)RouteBook.Check(map,policy);
  Num.Require(mode=="manual"||mode=="demo"||mode=="external","Control mode");
  Num.Finite(maxSeconds,1,3600,"run length");Num.Finite(light,.05,4,"ambient");
  Num.Require(devices!=null&&devices.Length<=32,"device count");
  var ids=new HashSet<string>();
  foreach(Device d in devices){
    d.Check(camera);Num.Require(ids.Add(d.id),"Duplicate device name");
    if(policy.competition&&d.kind=="encoder")d.enabled=false;
  }
  Num.Require(devices.Count(d=>d.kind=="camera"&&d.enabled)<=2,"At most two active image sources");
 }
}
[Serializable] public class Input {
 public double speed,steer,fan;
 public Input(){}
 public Input(double v,double a,double f){speed=v;steer=a;fan=f;}
 public void Check(){
   Num.Finite(speed,-PhysicsSpec.SpeedLimit,PhysicsSpec.SpeedLimit,"speed");Num.Finite(steer,-60,60,"steer");Num.Finite(fan,0,1,"fan");
 }
}
[Serializable] public class Request {
 public PauseRules breakpoints;
 public PilotSettings pilot;
 public int slot;
 public string op="",id="",value="";
 public Config config;
 public Input input;
 public int n,offset;
 public double level;
 public bool raw,record=true;
}
[Serializable] public class Observation {
 public string id,kind,status="waiting",encoding="",image="",tiny="",rgb="",wave="";
 [NonSerialized] public byte[] pixels,preview,colors,raw;
 [NonSerialized] internal byte[] palSource,palColorSource;
 public int seq,age,width,height;
 public double time,delivered;
 public bool valid,fresh;
 public double[] data=new double[0];
 public int[] quality=new int[0];
 public double[] aux=new double[0];
}
[Serializable] public class Signal {
 public int tick;public string type,id,detail;public int add;
}
[Serializable] public class Wheel {
 public double v,spin,theta,angle,slip,load,grip,fx,fy;
 public bool grid;
}
[Serializable] public class Post {
 public string id;
 public double x,y,sx,sy,vx,vy,r,h,spin,phase,peak,move;
 public bool charged,fallen;
 // z is the cylinder centre. The axis uses X forward, Y left, Z up.
 // Rotation is the solver quaternion in the renderer coordinate frame (X,Z,-Y).
 public double z,vz,wx,wy,qx,qy,qz,qw=1,ax,ay,az=1,tilt,peakTilt;
 public void Place(double lean,double heading) {
   double a=lean*Num.Rad,theta=heading*Num.Rad;
   ax=Math.Cos(theta)*Math.Sin(a);ay=Math.Sin(theta)*Math.Sin(a);az=Math.Cos(a);
   z=h*.5*az+r*Math.Sin(a);
   qx=-Math.Sin(theta)*Math.Sin(a*.5);qz=-Math.Cos(theta)*Math.Sin(a*.5);qw=Math.Cos(a*.5);
   peakTilt=tilt=lean;fallen=tilt>=70;
 }
 public V2 Pos {get{return new V2(x,y);}}
}
[Serializable] public class Car {
 public double x,y,yaw,vx,vy,w,pitch,roll,pitchRate,rollRate,z,vz,ax,ay,az,speed,servo,fan,suction,mesh,gap,floorGap,skid,dist;
 public int contact;
 public Wheel[] wheels={new Wheel(),new Wheel(),new Wheel(),new Wheel()};
 public V2 F {get{return V2.Dir(yaw);}}
 public V2 Pos {get{return new V2(x,y);}}
 public V2 Vel {get{return new V2(vx,vy);}}
}
[Serializable] public class Race {
 public string target="",active="";
 public bool blackout,ended;
 public int total,completed,penalty,streak;
 public string routeMode="practice";
 public int poolSize,routeNumber,startTick,stopTick=-1;
 public double shortestM,longestM,plannedM;
 public double peakLengthMm,peakWidthMm,peakScrapeMm,peakSlip,peakMesh,exitOffsetMm;
 public bool sizeWarning;
 public int gateContacts,firstExitTick=-1;
 public double firstExitOffsetMm;
 public string firstExitId="";
 public string[] planned=Array.Empty<string>();
 public string finish="";
 public string[] passed=new string[0];
}
[Serializable] public class Frame {
 public int tick,index;
 public double t;
 public Car car; public Post[] posts; public Input drive;
 public Race race;
 public Observation[] sensors;
 public Signal[] events;
 public string engine="",control="";
}
}
