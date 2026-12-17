using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using Needle;
partial class Suite {
 static Config Mechanics(){
   var c=Preset();
   c.devices=new[]{D(c,"imu"),D(c,"rearL"),D(c,"rearR")};
   c.mode="manual";return c;
 }
 static Config FixedHeat(){
  var c=Mechanics();
  c.policy=Json.Get<Policy>("{\"routeMode\":\"draw\",\"routes\":[[\"gate-1\",\"gate-1\",\"gate-2\",\"gate-3\",\"gate-1\"]],\"first\":0,\"interruptions\":false}");
  return c;
 }
 static void RepeatedRoute(){
   var c=FixedHeat();c.Check();
   var referee=new Referee(c,new Field(c.map));var r=referee.state;
   Require(r.total==5&&r.completed==0&&r.active=="gate-1","3 physical gates, 5 activations");
   referee.Cross(12,0);Require(r.active=="gate-1"&&r.completed==1,"hold must count the first pass");
   referee.Cross(43,0);Require(r.active=="gate-2"&&r.completed==2,"held door counts again");
   referee.Cross(50,2);Require(r.penalty==0,"first inactive");
   referee.Cross(58,0);Require(r.penalty==30,"second inactive");
   referee.Cross(70,1);referee.Cross(90,2);
   Require(!r.ended&&r.completed==4&&r.active=="gate-1","all distinct doors is not finish");
   referee.Cross(113,0);
   Require(r.ended&&referee.Live==null&&r.active==""&&r.finish=="complete","last pass closes beacon");
   Require(string.Join(",",r.passed)=="gate-1,gate-1,gate-2,gate-3,gate-1","ordered passages including revisits");
   referee.Cross(114,1);Require(r.streak==0&&r.penalty==30,"immutable result");
   Note("5 effective activations on 3 gates, 0.565 + 30 s");
 }
 static void RouteDraw(){
   var c=FixedHeat();
   c.policy=Json.Get<Policy>("{\"routeMode\":\"draw\",\"visits\":20,\"interruptions\":false}");
   var paths=new HashSet<string>();
   var dists=new List<double>();var numbers=new HashSet<int>();
   foreach(int seed in Enumerable.Range(0,100).Append(11)){
    c.policy.seed=seed;c.Check();var f=new Field(c.map);
    var judge=new Referee(c,f);var r=judge.state;
    Require(r.poolSize==30&&r.total==20,"a prebuilt bank of 30 equal-count routes");
    var seq=new List<string>();var point=f.start.Pos;double distance=0;
    for(int k=0;k<20;k++){
      var g=judge.Live;seq.Add(g.id);distance+=(g.pos-point).Len;point=g.pos;
      judge.Cross(100+k*100,judge.target);
    }
    Require(r.ended&&r.completed==20&&r.passed.SequenceEqual(seq)&&r.planned.SequenceEqual(seq),"all 20 visits");
    Require(seq.Distinct().Count()==3,"all gates in generated plan");
    if(numbers.Add(r.routeNumber))Require(paths.Add(string.Join(" ",seq)),"distinct routes");else Require(paths.Contains(string.Join(" ",seq)),"same seed, same plan");
    dists.Add(distance);
   }
   Require(numbers.Count>=24,"draw does not use the pool");
   Require(dists.Max()-dists.Min()<=dists.Average()*.15,"excessive spread of generated lengths");
   c.policy=Json.Get<Policy>("{\"routeMode\":\"draw\",\"visits\":7}");
   c.Check();Require(new Referee(c,new Field(c.map)).state.total==7,"20 cannot be hardcoded");
   var bad=FixedHeat();bad.policy.routes[0][1]="missing";bool rejected=false;
   try{bad.Check();}catch(ArgumentException){rejected=true;}Require(rejected,"unknown door not rejected");
   Note("{0} distinct draws, {1:F2} to {2:F2} m, arbitrary 7 and 20 visit tasks",numbers.Count,dists.Min(),dists.Max());
 }
 static void TimedRoute(){
   var c=FixedHeat();var p=c.policy;
   p.interruptions=true;p.blackout=1;p.minSwitch=p.maxSwitch=.5;p.downMin=p.downMax=2.5;
   var judge=new Referee(c,new Field(c.map));var r=judge.state;
   judge.TickPower(100);
   Require(r.blackout&&judge.Live==null&&r.target=="gate-1","timed interruption");
   judge.Cross(124,0);judge.Cross(182,0);
   Require(r.blackout&&r.completed==2&&r.target=="gate-2"&&judge.Live==null,"pass counts but never shortens the outage");
   judge.TickPower(599);Require(judge.Live==null,"late blackout sample");
   judge.TickPower(600);Require(r.active=="gate-2","2500 ms restore");
   p.blackout=0;judge.TickPower(700);
   Require(r.active=="gate-3"&&r.completed==2&&r.penalty==0,"early switch cannot fabricate credit");
   judge.Cross(705,2);judge.Cross(753,0);judge.Cross(802,1);
   Require(r.ended&&r.stopTick==802&&r.startTick==0&&r.active==""&&r.completed==5,"delayed task and final power-down");
   Require(string.Join(",",r.passed)=="gate-1,gate-1,gate-3,gate-1,gate-2","unserved target queued");
   c=FixedHeat();judge=new Referee(c,new Field(c.map));judge.TickPower(100000);
   Require(judge.Live.id=="gate-1","interruptions can be disabled to reproduce a route");
   Note("no power at 0.5 to 3.0 s, two valid passes, early change, no inflated progress, 4.010 s");
 }
 static void GateBeams(){
   var c=FixedHeat();var f=new Field(c.map);var car=Still(c);
   var j=new Referee(c,f);var g=f.gates[0];int tick=0;
   Action<double> go=x=>{car.x=g.pos.x+x;car.y=g.pos.y;j.Judge(++tick,car);};
   go(-.19);go(-.09);Require(j.state.completed==0,"no early beam");
   go(-.048);Require(j.state.completed==1,"front wheel breaks beam before tail");
   for(int i=0;i<100;i++)go(-.048);
   for(int i=-47;i<60;i++)go(i*.001);
   Require(j.state.completed==1,"wheels and gaps must not count twice");
   go(.2);go(.04);Require(j.state.completed==2,"reverse crossing rear wheel");
   go(-.2);car.y=g.pos.y+.5;car.x=g.pos.x;j.Judge(++tick,car);
   Require(j.state.streak==0&&j.state.completed==2,"outside finite beam");
   c.policy.beamMm=120;
   c.Check();f=new Field(c.map);j=new Referee(c,f);
   go(-.17);for(int k=-110;k<=120;k++)go(k*.001);
   Require(j.state.completed==0,"beam above the vehicle cannot be tripped");
   Note("10 mm both directions, beam occupied for 100 ticks, 120 mm above car");
 }
 static void FieldRules(){
   Config Course(int gates){
    var c=FixedHeat();c.policy.routes=Array.Empty<string[]>();
    var objects=new List<Element>{new Element{id="start",type="start",x=.25,y=1}};
    for(int i=0;i<gates;i++)objects.Add(new Element{id="g"+i,type="gate",x=.58+.63*(i%5),y=.8+1.12*(i/5),width=.27,height=.27});
    c.map.width=c.map.height=4;c.map.objects=objects.ToArray();return c;
   }
   void Refused(Config c,string detail){bool refused=false;try{c.Check();}catch(ArgumentException){refused=true;}Require(refused,detail);}
   foreach(int n in new[]{3,8,9,10}){
     var cfg=Course(n);cfg.Check();foreach(var gate in cfg.map.objects.Skip(1))gate.width=gate.height=.36;cfg.Check();
   }
   Refused(Course(2),"two gates");Refused(Course(11),"eleven gates");
   var test=Course(3);test.map.objects[1].x=.579;Refused(test,"499 mm to the edge");
   test=Course(3);test.map.objects[1].angle=45;Refused(test,"rotated footprint");
   test=Course(3);test.map.objects[1].width=.28;Refused(test,"non-standard opening");
   test=Course(3);test.map.objects[2].x=.59;Refused(test,"overlap");
   test=FixedHeat();test.map.objects.First(x=>x.type=="cylinder").y=1.60;Refused(test,"pillar clearance");
   test=FixedHeat();test.map.objects.First(x=>x.type=="grid").pitch=.011;Refused(test,"11 mm mesh");
   test=FixedHeat();test.map.objects.First(x=>x.type=="cylinder").radius=.099;Refused(test,"198 mm cylinder diameter");
   test=FixedHeat();test.map.objects.First(x=>x.type=="cylinder").height=.201;Refused(test,"201 mm cylinder height");
   test=FixedHeat();
   var first=test.map.objects.First(x=>x.type=="gate");
   var hill=test.map.objects.First(x=>x.type=="bump");
   var grid=test.map.objects.First(x=>x.type=="grid");
   hill.x=first.x-.27;hill.y=first.y;
   grid.x=first.x+.24;grid.y=first.y;grid.angle=27;grid.length=.23;grid.width=.16;
   foreach(double opening in new[]{.004,.010}){grid.pitch=opening;test.Check();}
   grid.width=.43;grid.length=.78;test.Check();
   grid.pitch=.003;Refused(test,"3 mm mesh");
   grid.pitch=.008;
   var post=test.map.objects.First(x=>x.type=="cylinder");
   post.x=first.x;post.y=first.y+.6;test.Check();
   post.y-=.001;Refused(test,"499 mm to outer edge");
   post.y+=.001;post.leanDeg=15;Refused(test,"draw starts upright");
   test=FixedHeat();test.policy.beamMm=8;Refused(test,"low beam");
   Note("3 to 10 gates, 200 mm diameter and height, 500/499 mm outer clearance, near-gate hills and cut or joined grids");
 }
 static void MeshOpenings(){
   foreach(double opening in new[]{.004,.008,.010}){
     var cfg=FixedHeat();
     var panel=cfg.map.objects.First(x=>x.type=="grid");
     panel.pitch=opening;panel.angle=31;
     var scene=new Optics(new Field(cfg.map));
     foreach(var axis in new[]{panel.F,panel.F.P}){
       foreach(int sign in new[]{-1,1}){
         var centre=panel.Pos;
         double Light(double offset){
           var p=centre+axis*(sign*offset);
           var hit=scene.Cast(new V3(p.x,p.y,.08),new V3(0,0,-1),.12);
           Near(hit.t,.08,1e-9,"no artificial mesh step");
           return hit.rho;
         }
         double half=opening/2;
         Require(Light(half-.00001)==Light(0)&&Light(0)<Light(half+.00001),"clear mesh width on each side of the centre");
       }
     }
   }
   Note("rotated mesh, 4/8/10 mm clear opening, no added step");
 }
 static void RollingEnvelope(){
   var c=FixedHeat();var car=Still(c);car.x=.31;car.y=.3;
   var j=new Referee(c,new Field(c.map));var link=new Steering(c.car);
   for(int i=0;i<=100;i++){
     car.yaw=i*.12;car.servo=(i-50)*.64*Num.Rad;link.Apply(car);j.Judge(i,car);
   }
   Require(!j.history.Any(e=>e.type=="size"),"yaw must not enlarge the car");
   c.car.pads=new[]{new Pad{x=.04,y=0,z=.03,l=.149,w=.112,h=.06}};
   j=new Referee(c,new Field(c.map));car.servo=0;link.Apply(car);j.Judge(1,car);
   Require(!j.history.Any(e=>e.type=="size"),"149 mm fits");
   car.pitch=10*Num.Rad;
   for(int tick=2;tick<=15;tick++)j.Judge(tick,car);
   Require(j.history.Count(e=>e.type=="size"&&e.tick==2)==1,"tilt violation detected exactly once");
   Require(j.state.penalty==0,"no invented size penalty");
   Note("150 mm body axes, steering sweep, yaw invariance and raised nose");
 }
 static void DriveAxles(){
   foreach(int direction in new[]{1,-1})foreach(string type in new[]{"rear","all"}){
    var c=Flat();c.physics=Json.Get<PhysicsSpec>("{\"driveAxle\":\""+type+"\"}");
    c.mode="manual";c.Check();
    using var run=new Run(c,new FreeSpace());
    run.requested=new Input{speed=direction*.59,steer=12,fan=0};
    for(int i=0;i<22;i++)run.Step();
    var car=run.drive.car;
    Require(car.wheels[2].fx*direction>0,"rear traction");
    bool driven=car.wheels[0].fx*direction>0&&car.wheels[1].fx*direction>0;
    Require(driven==(type=="all"),"front traction follows axle selection");
    Require(car.wheels[0].angle>car.wheels[1].angle&&car.wheels[1].angle>0,"Ackermann maintained");
    Note("{0} {1} front/rear forces {2:F3}, {3:F3} N",type,direction,car.wheels[0].fx,car.wheels[2].fx);
   }
 }
 static void FrameFinish(){
   foreach(var tone in new[]{"white","gray","sand"}){
    var c=Flat();c.policy=Json.Get<Policy>("{\"frameTone\":\""+tone+"\",\"training\":true}");
    using var run=new Run(c,new FreeSpace());
    var g=run.field.gates[0];var pt=g.uprights[0]-g.normal*.5;
    var hit=run.bank.scene.Cast(new V3(pt.x,pt.y,.11),new V3(g.normal.x,g.normal.y,0),.95);
    Near(hit.t,.488,1e-8,"unchanged frame depth");
    Require(hit.color==(tone=="white"?0xe4e4e4:tone=="gray"?0x868e96:0xe9d09c),"frame colour must reach optical sensors");
    Near(hit.rho,tone=="white"?.84:tone=="gray"?.34:.69,1e-9,"reflectance");
   }
   Note("3 observer and optical finishes, identical 24 mm geometry");
 }
 static void ExitProbe(){
   foreach(int sign in new[]{1,-1}){
     var cfg=Mechanics();var t=cfg.map.objects.First(q=>q.type=="gate");
     var j=new Referee(cfg,new Field(cfg.map));var car=Still(cfg);
     car.y=t.y;int tick=0;
     void At(double x,double y){
       car.x=t.x+sign*x;car.y=t.y+y;j.Judge(++tick,car);
     }
     At(-.24,0);At(0,0);At(.2,0);
     Require(j.state.completed==1&&j.state.firstExitTick<0,"measuring the gate itself is too early");
     At(.645,.011);At(.655,.015);
     Require(j.state.firstExitTick==5&&j.state.firstExitId==t.id,"measure 650 mm past first exit");
     Near(j.state.firstExitOffsetMm,13,1e-7,"interpolated lateral offset");
     At(.88,.06);
     Near(j.state.firstExitOffsetMm,13,1e-7,"first reading frozen");
   }
   Note("forward and reverse exit offset measured 650 mm after first gate");
 }
 static void RefereeTest(){
  Config c=Mechanics();
  var p=c.policy;
  var f=new Field(c.map);
  var car=Still(c);var g=f.gates;
  car.x=.33;car.y=1.6;
  int tick=0;
  var judge=new Referee(c,f);
  Action<double> move=x=>{car.x=x;judge.Judge(++tick,car);};
  var x0=g[0].pos.x;
  foreach(var coordinate in new[]{x0-.15,x0-.065,x0-.02,x0-.1,x0-.15})move(coordinate);
  Require(judge.state.completed==0&&judge.state.penalty==0,"nose only");
  foreach(var coordinate in new[]{x0-.05,x0,x0+.055})move(coordinate);
  Require(judge.state.completed==0,"tail still in frame");
  move(x0+.072);Require(judge.state.completed==1,"whole car");
  move(x0);move(x0-.1);Require(judge.state.streak==1&&judge.state.penalty==0,"first return");
  move(x0);move(x0+.1);Require(judge.state.streak==2&&judge.state.penalty==30,"second inactive");
  double x2=g[1].pos.x;
  move(x2-.11);move(x2);move(x2+.1);
  Require(judge.state.streak==0&&judge.state.completed==2,"active resets");
  move(x2);move(x2-.1);Require(judge.state.penalty==30,"first allowed again");
  car.y=5;move(8);move(9);Near(judge.state.penalty,30,0,"out of field");
  foreach(double duration in new[]{.5,2.5}){
   f=new Field(c.map);judge=new Referee(c,f);car.y=1.6;
   tick=0;move(x0-.14);judge.Cut(1,duration);
   Require(judge.Live==null&&judge.state.active==""&&judge.state.target==g[0].id,"power off");
   for(int j=1;j<=duration*200;j++){
     judge.TickPower(j);Require(judge.Live==null,"early power");
   }
   judge.TickPower(1+(int)(duration*200));Require(judge.Live!=null,"late power");
   judge.Cut(tick,duration);move(x0);move(x0+.11);
   Require(judge.state.completed==1&&judge.state.penalty==0,"valid on cut");
  }
  // Extreme steering adds width beyond the nominal straight-line AABB.
  f=new Field(c.map);judge=new Referee(c,f);car.y=1.6+.121;car.servo=32*Num.Rad;
  new Steering(c.car).Apply(car);move(x0-.14);move(x0);move(x0+.14);
  Require(judge.state.completed==0,"wheel envelope should prevent a false crossing");
  car.servo=0;new Steering(c.car).Apply(car);car.y=1.6;
  p.training=false;p.hold=1;p.first=0;p.blackout=0;p.minSwitch=p.maxSwitch=.55;
  f=new Field(c.map);judge=new Referee(c,f);judge.TickPower(110);Require(judge.target!=0,"early switch");
  judge.Set(112,1);judge.Cross(115,1);Require(judge.target==1,"held");
  judge.Cross(119,1);Require(judge.state.completed==1,"repeat");
  judge.Cross(125,0);judge.Cross(126,0);Near(judge.state.penalty,30,0,"ledger");
  judge.Set(131,0);judge.Cross(132,0);judge.Set(150,2);judge.Cross(158,2);
  Require(judge.state.completed==3&&judge.state.ended&&judge.state.finish=="complete","terminal");
  Near(158*Num.DT+judge.state.penalty,30.79,1e-8,"score");
  Note("nose rejected, tail confirmed, inactive 0/30s, cuts 0.5/2.5s, wheel clearance, switch/hold/repeat complete in {0}s",158*Num.DT+judge.state.penalty);
 }
 static void Legacy(){
   foreach(bool legacy in new[]{false,true})foreach(double mm in new[]{99,100,101}){
    Config c=Mechanics();c.policy.legacy=legacy;
    var f=new Field(c.map);
    var judge=new Referee(c,f);var car=Still(c);
    var p=f.posts[0];
    p.y=p.sy+.0006*mm;p.x=p.sx+.0008*mm;
    for(int i=0;i<=200;i++)judge.Judge(i,car);
    Near(judge.state.penalty,legacy&&mm>100?30:0,0,"threshold");
    Require(judge.history.Count(v=>v.type=="pushed")== (mm>100?1:0),"deduplication");
    Note("{0} {1}mm {2}s",legacy?"legacy":"current",mm,judge.state.penalty);
   }
 }
 static void Linkage(){
   var b=Preset().car;
   var s=new Steering(b);var car=new Car();
   double max=0,length=0,mirror=0;
   for(int i=0;i<=640;i++){
     double a=i*.05*Num.Rad;
     car.servo=a;s.Apply(car);double l=car.wheels[0].angle,r=car.wheels[1].angle;
     if(i>=100)Require(l>r,"inside turn");
     double err=Math.Abs(s.Ideal(l)-r)*Num.Deg;
     max=Math.Max(max,err);
     length=Math.Max(length,Math.Abs((s.Joint(1,l)-s.Joint(-1,r)).Len-b.k+2*b.toe));
     car.servo=-a;s.Apply(car);
     mirror=Math.Max(mirror,Math.Abs(car.wheels[0].angle+r)*Num.Deg);
     Near(car.wheels[1].angle,-l,1e-9,"mirror");
   }
   Near(max,0,1,"ideal ackermann");Near(mirror,0,.5,"mirror");Near(length,0,.000001,"tie closure");
   Note("1281 angles, closure error {0:E3}m, mirror {1:F7}deg, ideal max {2:F5}deg",length,mirror,max);
 }
 static void Terrain(){
  foreach(double fan in new[]{0.0,.7}){
   var c=Mechanics();var sim=new Run(c,new FreeSpace());var body=sim.drive.car;var b=c.car;
   var grid=sim.field.grids[0];var xs=new[]{grid.center.x-.36,grid.center.x-grid.length*.5,grid.center.x,grid.center.x+.37};
   var force=new double[4];var cover=new double[4];
   for(int j=0;j<4;j++){
     body.x=xs[j]-.04+b.cg;body.y=grid.center.y;
     for(int i=0;i<300;i++)sim.drive.Step(new Input(0,0,fan));
     force[j]=body.suction;cover[j]=body.mesh;
   }
   if(fan==0)Require(force.All(x=>x==0),"zero");
   else{
    Require(force[0]>force[1]&&force[1]>force[2]&&force[2]>0,"partial coverage");
    Near(force[0],force[3],force[0]*.05,"recovery");Near(cover[1],.5,.04,"half covered");
   }
   body.x=grid.center.x;body.y=grid.center.y-grid.width*.5;
   for(int j=0;j<3;j++)sim.drive.Step(new Input());
   for(int j=0;j<4;j++){
    Near(body.wheels[j].grip,c.physics.mu*(j%2==0?c.physics.meshMu:1),1e-6,"one-sided grid");
   }
   Note("fan {0:F1}: {1}N, cover {2:P1} half, one-sided OK",fan,string.Join("/",force.Select(v=>v.ToString("F4"))),cover[1]);
   sim.Dispose();
  }
  var braking=new List<double>();
  foreach(double mu in new[]{1.0,.25}){
   var c=Mechanics();
   var grid=c.map.objects.First(v=>v.type=="grid");grid.x=1.1;grid.length=2.1;
   c.physics.meshMu=mu;
   using(var sim=new Run(c,new FreeSpace())){
    var car=sim.drive.car;
    car.vx=1;car.speed=1;
    for(int i=0;i<4;i++)car.wheels[i].v=1;
    double x=car.x;
    int t=0;
    while(car.speed>.02&&t++<600)sim.drive.Step(new Input(0,0,0));
    Require(t<600,"brake timeout");
    braking.Add(car.x-x);
   }
  }
  Require(braking.Last()>braking.First(),"grid braking");
  var cfg=Mechanics();
  using(var sim=new Run(cfg,new FreeSpace())){
   var car=sim.drive.car;var b=cfg.car;double hill=sim.field.bumps[0].center.x;
   double lo=1,hi=-1,minimum=.5;var d=D(Preset(),"eye");
   car.x=hill-.18;
   for(int i=0;i<300;i++){
    sim.drive.Step(new Input(.35,0,.4));
    var axis=new Mount(car,b,d).axes;
    Near(axis.x.z,Math.Sin(car.pitch),1e-5,"camera pitch");
    hi=Math.Max(hi,car.pitch);lo=Math.Min(lo,car.pitch);minimum=Math.Min(minimum,car.gap);
   }
   Require(hi>.045&&lo<-.045&&minimum>0,"hill");
   Note("brake {0:F3} vs {1:F3}m, pitch {2:F3} to {3:F3}deg, gap {4:F3}mm",braking[0],braking[1],lo*Num.Deg,hi*Num.Deg,minimum*1000);
  }
 }
}
