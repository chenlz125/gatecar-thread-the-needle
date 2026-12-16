using System;
using System.Linq;
using System.Collections.Generic;
namespace Needle {
// R22. The clear square is measured above the crown. All shoes and elbows
// stay outside it. The 160 mm sill is part of the wheel and ray height fields.
// Crown width and the three shoe tiers are modelling choices, not event tolerances.
public struct GateBlock {
 public double depth,side,wide,z0,z1;
 public int color;
 public GateBlock(double dx,double center,double dy,double bottom,double top,int material){
    depth=dx;side=center;wide=dy;z0=bottom;z1=top;color=material;
 }
}
public sealed class Gate {
 public const double Sill=.004,Edge=0,Flat=.020,Run=.080,Side=.027,Half=.007;
 public const int PVC=0xe4e4e4,Shoe=0x9fbaff,Corner=0xffdb5d;
 public GateBlock[] blocks;
 public double Rise(V2 p){
   double x=Math.Abs((p-pos).Dot(normal));
   if(x>Run||Math.Abs((p-pos).Dot(axis))>w*.5+Side)return 0;
   return x<=Flat?Sill:Edge+(Sill-Edge)*(Run-x)/(Run-Flat);
 }
 public double top {get{return h+Sill;}}
 public string id;
 public V2 pos,normal,axis;
 public double w,h;
 public int approach;
 public bool entering,passed,valid,beamArmed;
 public V2[] uprights;
 public V3[] corners;
 public double ampTurns=5;
 public int finishColor=PVC;
 public double reflectance=.84;
 public void Finish(string tone){
   finishColor=tone=="gray"?0x868e96:tone=="sand"?0xe9d09c:PVC;
   reflectance=tone=="gray"?.34:tone=="sand"?.69:.84;
 }
 public Gate(Element elm) {
  id=elm.id;pos=elm.Pos;normal=elm.F;axis=normal.P;w=elm.width;h=elm.height;
  uprights=new[]{pos+axis*(w*.5+Half),pos-axis*(w*.5+Half)};
  V2 a=uprights[0],b=uprights[1];
  corners=new[]{new V3(a.x,a.y,Sill*.5),new V3(a.x,a.y,top+Half),new V3(b.x,b.y,top+Half),new V3(b.x,b.y,Sill*.5)};
  var parts=new List<GateBlock>();
  for(int i=-1;i<=1;i+=2){
    double u=(w*.5+Half)*i,foot=(w*.5+.0095)*i;
    parts.Add(new GateBlock(.024,u,.014,.051,top-.030,PVC));
    parts.Add(new GateBlock(.064,foot,.019,0,.012,Shoe));
    parts.Add(new GateBlock(.048,foot,.019,.012,.025,Shoe));
    parts.Add(new GateBlock(.036,foot,.019,.025,.051,Shoe));
    parts.Add(new GateBlock(.0286,(w*.5+.0089)*i,.0178,top-.030,top+.0178,Corner));
    parts.Add(new GateBlock(.0286,(w*.5-.015)*i,.030,top,top+.0178,Corner));
  }
  parts.Add(new GateBlock(.024,0,w-.060,top,top+.014,PVC));
  blocks=parts.ToArray();
 }
 // Exact straight-wire Biot-Savart integral, scaled by ampere turns in the receiver model.
 public V3 Field(V3 at) {
  V3 sum=new V3();
  for(int j=0;j<4;j++){
   V3 a=at-corners[j],b=at-corners[(j+1)%4];
   double al=Math.Max(.001,a.Len),bl=Math.Max(.001,b.Len);
   double q=al*bl+a.Dot(b);
   if(q<1e-10)continue;
   sum+=a.Cross(b)*((al+bl)/(al*bl*q));
  }
  return sum*(1e-7*ampTurns);
 }
}
public struct Patch {
 public V2 center,axis;
 public double length,width,pitch,r,h;
 public Patch(Element e){center=e.Pos;axis=e.F;length=e.length;width=e.width;pitch=e.pitch;r=e.radius;h=e.height;}
 public bool Inside(V2 p){
  V2 d=(p-center).Local(axis);
  return Math.Abs(d.x)<=length*.5 && Math.Abs(d.y)<=width*.5;
 }
 public double Height(V2 p){
  double d=(p-center).Dot(p-center)/(r*r);
  return d>=1?0:h*(1-d)*(1-d);
 }
}
public sealed class Field {
 public Gate[] gates;
 public Post[] posts;
 public Patch[] bumps,grids;
 public Element start;
 public Course map;
 public Field(Course course){
  map=course;var el=course.objects;start=el.First(t=>t.type=="start");
  gates=el.Where(t=>t.type=="gate").Select(t=>new Gate(t)).ToArray();
  posts=el.Where(t=>t.type=="cylinder").Select(t=>{
    var p=new Post{id=t.id,x=t.x,y=t.y,sx=t.x,sy=t.y,r=t.radius,h=t.height};
    p.Place(t.leanDeg,t.angle);return p;
  }).ToArray();
  bumps=el.Where(t=>t.type=="bump").Select(t=>new Patch(t)).ToArray();
  grids=el.Where(t=>t.type=="grid").Select(t=>new Patch(t)).ToArray();
 }
 public bool Grid(V2 p){for(int i=0;i<grids.Length;i++)if(grids[i].Inside(p))return true;return false;}
 public double Height(V2 p){
  double z=0;
  for(int i=0;i<bumps.Length;i++)z=Math.Max(z,bumps[i].Height(p));
  for(int i=0;i<gates.Length;i++)z=Math.Max(z,gates[i].Rise(p));
  return z;
 }
 public bool NearRamp(V2 center,BodySpec b){
  double reach=Num.Hyp(Math.Max(Math.Abs(b.xmin-b.cg),Math.Abs(b.xmax-b.cg)),.5*b.width+Math.Abs(b.cgy))+.013;
  foreach(var g in gates)if(Math.Abs((center-g.pos).Dot(g.normal))<reach+Gate.Run&&Math.Abs((center-g.pos).Dot(g.axis))<reach+g.w*.5+Gate.Side)return true;
  return false;
 }
 const double intakeRadius=.0131;
 static double Primitive(double x){
  x=Num.Clip(x,0,intakeRadius);
  return .5*(x*Math.Sqrt(Math.Max(0,intakeRadius*intakeRadius-x*x))+intakeRadius*intakeRadius*Math.Asin(x/intakeRadius));
 }
 static double Quarter(double x,double y){
  double a=Math.Min(intakeRadius,Math.Abs(x)),b=Math.Min(intakeRadius,Math.Abs(y));
  double edge=Math.Min(a,Math.Sqrt(Math.Max(0,intakeRadius*intakeRadius-b*b)));
  return Math.Sign(x)*Math.Sign(y)*(b*edge+Primitive(a)-Primitive(edge));
 }
 public double Coverage(V2 p,V2 dir){
  // Exact area integral for a circular intake over an arbitrarily rotated grid.
  // A disk of this size cannot see two opposite edges of a legal 50mm+ patch.
  double total=0;int owners=0;
  foreach(var m in grids){
   V2 c=(m.center-p).Local(m.axis);
   double u=m.length*.5,v=m.width*.5,r=intakeRadius;
   if(Math.Abs(c.x)>u+r||Math.Abs(c.y)>v+r)continue;
   if(Math.Abs(c.x)<=u-r&&Math.Abs(c.y)<=v-r)return 1;
   double a=Quarter(c.x+u,c.y+v)-Quarter(c.x-u,c.y+v)-Quarter(c.x+u,c.y-v)+Quarter(c.x-u,c.y-v);
   if(a>1e-14){total+=a;owners++;}
  }
  if(owners<=1)return Num.Clip(total/(Math.PI*intakeRadius*intakeRadius),0,1);
  // Overlapping grid patches count only once. Use paired points in equal-area annuli.
  int hits=0;
  const int M=256;
  for(int j=0;j<M;j++){
    double a=(j+.25)*2.399963229728653,s=intakeRadius*Math.Sqrt((j+.5)/M);
    var d=new V2(s*Math.Cos(a),s*Math.Sin(a)).Global(dir);
    if(Grid(p+d))hits++;if(Grid(p-d))hits++;
  }
  return hits/(2.0*M);
 }
}
public sealed class Referee {
 readonly Field f;
 readonly Policy policy;
 readonly BodySpec body;
 readonly Steering linkage;
 readonly Envelope[] envelopes;
 readonly Rand rng;
 readonly int[] scheduled;
 readonly int[] original;
 readonly List<string> visits=new List<string>();
 public Race state=new Race();
 public List<Signal> history=new List<Signal>();
 public int target;
 public int due;
 int wake=-1;
 int previousContact;
 // Diagnostic only. A 500 mm grid behind the 80 mm sill ends at +580 mm.
 // Measure the centre after the rear wheels clear it, separately from the last trigger.
 Gate exitProbe;
 int exitDirection;
 double lastDepth,lastLateral;
 void Passage(Car car,Gate gate,int direction){
    var d=car.Pos-gate.pos;
    state.exitOffsetMm=d.Dot(gate.axis)*1000;
    if(state.completed!=0||direction==0)return;
    exitProbe=gate;exitDirection=direction;
    lastDepth=direction*d.Dot(gate.normal);lastLateral=d.Dot(gate.axis);
 }
 void ProbeExit(int tick,Car car){
    if(exitProbe==null)return;
    var d=car.Pos-exitProbe.pos;
    double depth=exitDirection*d.Dot(exitProbe.normal),lateral=d.Dot(exitProbe.axis);
    const double sample=.650;
    if(lastDepth<sample&&depth>=sample){
      state.firstExitOffsetMm=1000*(lastLateral+(lateral-lastLateral)*(sample-lastDepth)/(depth-lastDepth));
      state.firstExitTick=tick;state.firstExitId=exitProbe.id;exitProbe=null;
    }
    lastDepth=depth;lastLateral=lateral;
 }
 public Referee(Config cfg,Field field){
  f=field;policy=cfg.policy;body=cfg.car;rng=new Rand(policy.seed);
  linkage=new Steering(body);envelopes=new Envelope[Math.Max(1,body.pads.Length)+4];
  state.routeMode=policy.routeMode;
  if(policy.Draw){
    var book=RouteBook.Prepare(field,policy);
    state.poolSize=book.Length;
    int pick=new Random(policy.seed).Next(book.Length);
    state.routeNumber=pick+1;
    original=book[pick];scheduled=(int[])original.Clone();
    var lengths=book.Select(path=>RouteBook.Length(f,path)).ToArray();
    state.plannedM=lengths[pick];state.shortestM=lengths.Min();state.longestM=lengths.Max();
    state.total=scheduled.Length;target=scheduled[0];
  }else{
    state.total=field.gates.Length;
    target=policy.first>=0&&policy.first<state.total?policy.first:rng.Get(state.total);
  }
  state.startTick=0;
  Switch(0,target,"start"); Sync();
 }
 public Gate Live {get{return state.blackout||state.ended?null:f.gates[target];}}
 void Sync(){
  state.target=f.gates[target].id;
  state.active=Live==null?"":Live.id;
 }
 public Action<Signal> emitted;
 public void Log(int tick,string type,string id,string details="",int add=0){
  history.Add(new Signal{tick=tick,type=type,id=id,detail=details,add=add});state.penalty+=add;
  if(emitted!=null)emitted(history[history.Count-1]);
  if(history.Count>1024)history.RemoveRange(0,256);
 }
 void Next(int tick){due=tick+(int)Math.Round(200*(policy.minSwitch+rng.Unit()*(policy.maxSwitch-policy.minSwitch)));}
 int Choose(){
  if(state.total==1)return 0;
  int[] options=Enumerable.Range(0,state.total).Where(i=>i!=target&&!f.gates[i].passed).ToArray();
  if(options.Length==0)return target;
  return policy.training?options[0]:options[rng.Get(options.Length)];
 }
 void Switch(int tick,int id,string why){
   target=id;wake=-1;state.blackout=false;Next(tick);Sync();Log(tick,why,state.target);
 }
 internal void Cut(int tick,double seconds){
  wake=tick+Math.Max(1,(int)Math.Round(200*seconds));state.blackout=true;Sync();Log(tick,"blackout",state.target,seconds.ToString("F3")); 
 }
 internal void Set(int tick,int index){Switch(tick,index,"switch");}
 public void TickPower(int tick){
  if(state.ended)return;
  if(state.blackout){ if(tick>=wake)Switch(tick,target,"restore");return; }
  if((policy.Draw?!policy.interruptions:policy.training)||tick<due)return;
  if(rng.Unit()<policy.blackout){
    Cut(tick,policy.downMin+rng.Unit()*(policy.downMax-policy.downMin));
  }else if(policy.Draw){
    // The rules describe switching before the pass, not how to reschedule
    // the unmet visit. Keep its credit outstanding at the end of our queue.
    int k=state.completed,next=k;
    while(next<scheduled.Length&&scheduled[next]==target)next++;
    if(next==scheduled.Length){Next(tick);return;}
    int count=next-k;
    Array.Copy(scheduled,next,scheduled,k,scheduled.Length-next);
    for(int i=scheduled.Length-count;i<scheduled.Length;i++)scheduled[i]=target;
    Switch(tick,scheduled[k],"early");
  }else Switch(tick,Choose(),"switch");
 }
 public void End(int tick,string reason){
  if(state.ended)return;
  state.ended=true;state.finish=reason;state.stopTick=tick;
  state.blackout=false;wake=-1;
  if(policy.Draw)state.planned=original.Select(i=>f.gates[i].id).ToArray();
  Sync();Log(tick,reason,"");
 }
 public void Cross(int tick,int id){
  if(state.ended)return;
  Gate g=f.gates[id];
  if(id!=target) {
    state.streak++;
    int add=(state.streak>=2||policy.legacy)?30:0;
    Log(tick,"inactive",g.id,state.streak.ToString(),add);return;
  }
  state.streak=0;
  Log(tick,g.passed?"repeat":"pass",g.id,state.blackout?"allowed during interruption":"");
  if(policy.Draw){
    visits.Add(g.id);state.passed=visits.ToArray();state.completed=visits.Count;
    g.passed=true;
    if(state.completed==state.total){End(tick,"complete");return;}
    int next=scheduled[state.completed];
    if(state.blackout){
      target=next;Sync();Log(tick,"pending",state.target);
    }else Switch(tick,next,next==target?"hold":"switch");
    return;
  }
  if(!g.passed){
   g.passed=true;state.completed++;
   state.passed=f.gates.Where(t=>t.passed).Select(t=>t.id).ToArray();
  }
  if(state.completed==state.total){End(tick,"complete");return;}
  if(!policy.training&&rng.Unit()<policy.hold)Switch(tick,target,"hold");
  else Switch(tick,Choose(),"switch");
 }
 struct Envelope {
  public V2 p,f,l,u;
  readonly V3 centre,xEdge,yEdge,zEdge;
  public double top;
  public Envelope(V3 center,Basis tilt,V2 q,double z,double angle,double length,double width,double height){
   V3 axis=tilt.ToWorld(new V3(q.x,q.y,z))+center;
   double co=Math.Cos(angle),si=Math.Sin(angle);
   V3 x=(tilt.x*co+tilt.y*si)*(.5*length),y=(tilt.y*co-tilt.x*si)*(.5*width),up=tilt.z*(.5*height);
   centre=axis;xEdge=x;yEdge=y;zEdge=up;
   p=axis.XY;f=x.XY;l=y.XY;u=up.XY;top=axis.z+Math.Abs(x.z)+Math.Abs(y.z)+Math.Abs(up.z);
  }
  // Intersect a finite horizontal receiver segment with this oriented solid.
  // The three edge vectors are half-extents, including roll, pitch and steering.
  static bool Clip(V3 edge,V3 from,V3 dir,ref double lo,ref double hi){
   double bound=edge.Dot(edge),u=from.Dot(edge),v=dir.Dot(edge);
   if(Math.Abs(v)<1e-13)return Math.Abs(u)<=bound+1e-13;
   double mid=-u/v,range=bound/Math.Abs(v);
   lo=Math.Max(lo,mid-range);hi=Math.Min(hi,mid+range);
   return lo<=hi;
  }
  public bool Blocks(Gate gate,double height){
   V3 from=new V3(gate.pos.x,gate.pos.y,height)-centre;
   V3 dir=new V3(gate.axis.x,gate.axis.y,0);
   double lo=-gate.w*.5,hi=-lo;
   return Clip(xEdge,from,dir,ref lo,ref hi)&&Clip(yEdge,from,dir,ref lo,ref hi)&&Clip(zEdge,from,dir,ref lo,ref hi);
  }
  public double Radius(V2 axis){return Math.Abs(f.Dot(axis))+Math.Abs(l.Dot(axis))+Math.Abs(u.Dot(axis));}
 }
 void UpdateBounds(Car car){
   var tilt=new Basis(car.yaw,car.pitch,car.roll);
   var z=new V3(car.x,car.y,body.cgz+car.z);
   if(body.pads.Length==0)envelopes[4]=new Envelope(z,tilt,new V2(.5*(body.xmin+body.xmax)-body.cg,-body.cgy),body.height*.5-body.cgz,0,body.xmax-body.xmin,body.width,body.height);
   for(int j=0;j<body.pads.Length;j++){
     var p=body.pads[j];
     envelopes[4+j]=new Envelope(z,tilt,p.Point(body,car),p.z-body.cgz,p.pivot==0?0:car.wheels[p.pivot>0?0:1].angle,p.l,p.w,p.h);
   }
   for(int j=0;j<4;j++)envelopes[j]=new Envelope(z,tilt,linkage.WheelCenter(j,car),body.r-body.cgz,car.wheels[j].angle,2*body.r,body.tread,2*body.r);
 }
 void Measure(int tick,Car car){
  // Measure along the car's heading, not the field axes. Turning on the
  // spot does not enlarge a vehicle. Steering, roll and pitch still matter.
  var forward=car.F;var left=forward.P;
  double a=double.MaxValue,b=double.MinValue,c=double.MaxValue,d=double.MinValue;
  foreach(var shape in envelopes){
    V2 q=shape.p-car.Pos;double x=q.Dot(forward),y=q.Dot(left);
    double rx=shape.Radius(forward),ry=shape.Radius(left);
    a=Math.Min(a,x-rx);b=Math.Max(b,x+rx);c=Math.Min(c,y-ry);d=Math.Max(d,y+ry);
  }
  state.peakLengthMm=Math.Max(state.peakLengthMm,(b-a)*1000);
  state.peakWidthMm=Math.Max(state.peakWidthMm,(d-c)*1000);
  if(!state.sizeWarning&&Math.Max(state.peakLengthMm,state.peakWidthMm)>150.000001){
    state.sizeWarning=true;
    Log(tick,"size","",FormattableString.Invariant($"{(b-a)*1000:F2} × {(d-c)*1000:F2} mm"));
  }
  state.peakScrapeMm=Math.Max(state.peakScrapeMm,car.skid*1000);
  state.peakMesh=Math.Max(state.peakMesh,car.mesh);
  if(Math.Abs(car.speed)>=.05)foreach(var wheel in car.wheels)
    state.peakSlip=Math.Max(state.peakSlip,Math.Abs(wheel.slip));
 }
 public void Prime(Car car){
  UpdateBounds(car);Measure(0,car);
  if(!policy.Draw)return;
  foreach(var g in f.gates){
    g.beamArmed=!envelopes.Any(h=>h.Blocks(g,Gate.Sill+policy.beamMm*.001));
  }
 }
 public void Judge(int tick,Car car){
  if(state.ended)return;
  foreach(var p in f.posts){
    // A training event never changes the contest score. Hysteresis rejects rocking.
    if(!p.fallen && p.tilt>=70){p.fallen=true;Log(tick,"tipped",p.id,"70°",0);}
    else if(p.fallen && p.tilt<=20){p.fallen=false;Log(tick,"upright",p.id,"20°",0);}
    p.move=Num.Hyp(p.x-p.sx,p.y-p.sy);p.peak=Math.Max(p.peak,p.move);
    if(p.move>.1000000001&&!p.charged){
     p.charged=true;Log(tick,"pushed",p.id,"0.100 m",policy.legacy?30:0);
    }
  }
  if((car.contact&1)!=0&&(previousContact&1)==0){Log(tick,"contact","frame");state.gateContacts++;}
  if((car.contact&2)!=0&&(previousContact&2)==0)Log(tick,"contact","cylinder");
  previousContact=car.contact;
  UpdateBounds(car);Measure(tick,car);ProbeExit(tick,car);
  for(int j=0;j<f.gates.Length;j++){
   var gate=f.gates[j];
   double low=double.MaxValue,high=-double.MaxValue;
   bool fits=true;
   foreach(var hull in envelopes){
     V2 d=hull.p-gate.pos;
     double offset=d.Dot(gate.normal),r=hull.Radius(gate.normal);
     low=Math.Min(low,offset-r);high=Math.Max(high,offset+r);
     if(Math.Abs(d.Dot(gate.axis))+hull.Radius(gate.axis)>gate.w*.5+1e-6||hull.top>gate.top+1e-6)fits=false;
   }
   int side=low>0?1:high<0?-1:0;
   if(policy.Draw){
    // Re-arm only after the complete vehicle has left the plane, so an axle
    // gap or a held transmitter cannot create a second visit on this crossing.
    if(side!=0){gate.beamArmed=true;gate.approach=side;}
    else if(gate.beamArmed)foreach(var hull in envelopes){
      if(!hull.Blocks(gate,Gate.Sill+policy.beamMm*.001))continue;
      if(j==target)Passage(car,gate,gate.approach!=0?-gate.approach:Math.Sign(car.vx*gate.normal.x+car.vy*gate.normal.y));
      gate.beamArmed=false;Cross(tick,j);break;
    }
    if(state.ended)break;
    continue;
   }
   if(side!=0){
    if(gate.entering&&gate.valid&&gate.approach!=0&&side!=gate.approach&&fits){
      if(j==target)Passage(car,gate,side);
      Cross(tick,j);
    }
    gate.approach=side;gate.entering=false;gate.valid=false;
   } else if(!gate.entering){gate.entering=true;gate.valid=fits;}
   else if(!fits)gate.valid=false;
   if(state.ended)break;
  }
 }
}
}
