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
