using System;
using System.IO;
using System.Linq;
using System.Collections.Generic;
using Needle;
partial class Suite{
 static void Samples(){
  var c=Preset();
  var body=Still(c);body.x=.73;body.y=1.6;
  var field=new Field(c.map);var bank=new Bank(c,field);
  int[] lastSeq=new int[bank.ports.Length],arrivals=new int[bank.ports.Length],samples=null;
  int start=200,stop=start+12000;
  string output="work/reports/"+mode+"-cadence.csv";
  double worst=-1;
  for(int t=1;t<=stop;t++){
    bank.Tick(body,field.gates[0],t);
    if(t==start)samples=bank.ports.Select(v=>v.samples).ToArray();
    for(int j=0;j<bank.ports.Length;j++){
     var p=bank.ports[j];var z=p.current;
     if(z.fresh){
      Require(z.seq==lastSeq[j]+1,"skipped sequence "+z.id);
      lastSeq[j]=z.seq;
      if(t>start)arrivals[j]++;
      Require(z.delivered+1e-7>=z.time,"early delivery");
      double need=p.d.delayMs;
      if(p.d.kind=="sonar")need=Math.Max(need,1000*(z.aux[1]-z.time));
      double late=(z.delivered-z.time)*1000-need;
      Require(late>=-.00011&&late<=5.00011,"timing "+z.id+" ms "+late);
      worst=Math.Max(worst,late);
     }
    }
  }
  using(var w=new StreamWriter(output)){
    w.WriteLine("id,kind,hz,expected,produced,delivered,lost,peak_queue,age_ms");
    for(int j=0;j<bank.ports.Length;j++){
      var p=bank.ports[j];
      int count=p.samples-samples[j];
      Near(count,p.d.hz*60,1,p.d.id+" rate");Near(arrivals[j],p.d.hz*60,1,p.d.id+" deliveries");
      Near(p.lost,0,0,"drop");Require(p.peak<=8,"backlog");
      w.WriteLine(string.Join(",",new object[]{p.d.id,p.d.kind,p.d.hz,(int)(60*p.d.hz),count,arrivals[j],p.lost,p.peak,p.current.age}));
    }
  }
  var eye=bank.ports.First(s=>s.d.kind=="camera").camera;
  if(c.camera.Line)Near(eye.lines-start,12000,1,"line cadence");
  else {Near(eye.fields-50,3000,1,"field cadence");Near(eye.completed-25,1500,1,"frame cadence");}
  Note("16 ports for 60s, total {0} delivered, worst quantization {1:F4}ms; eye={2} {3}",arrivals.Sum(),worst,arrivals[0],c.camera.Line?"lines":"frames");
 }

 static void Faults(){
  var c=Flat();var car=Still(c);
  var field=new Field(c.map);var scene=Empty(c);
  var gate=field.gates[0];
  car.x=.63;car.y=1.6;
  foreach(string id in new[]{"coilL","eye","ir1","tof","imu","echoL","rearL"}){
   var d=D(c,id);d.yaw=d.pitch=d.roll=0;
   scene.panels=new[]{new Target(new V3(.92,1.6,.085),new V3(-1,0,0),1,1,.55,0x707070)};
   var s=new Sensor(d,32,c,scene);int t=0;
   Action<int> pump=n=>{for(int j=0;j<n;j++)s.Tick(car,gate,++t);};
   pump(40);Require(s.current.valid,id+" setup: "+s.current.status);
   var seed=s.current;
   Func<double> read=()=>d.kind=="camera"?s.current.pixels[s.current.pixels.Length/2]:s.current.data[0];
   double baseline=read();
   foreach(string kind in new[]{"freeze","offline","drop","disabled"}){
     int mark=s.current.seq;
     s.Change(kind);pump(40);
     Require(!s.current.valid&&!s.current.fresh&&s.current.status==kind,id+" fault="+kind);
     if(kind!="disabled")Require(mark==s.current.seq&&s.current.age>=195,id+" stale u");
     s.Change("ok");pump(40);
     Require(s.current.valid&&s.current.seq>mark,id+" recovery");
   }
   s.Change("bias");pump(30);
   double offset=read()-baseline;
   Require(Math.Abs(offset)>=.5,id+" offset");
   s.Change("noise");var vals=new List<double>();
   for(int j=0;j<180;j++){pump(1);if(s.current.fresh)vals.Add(read());}
   Require(vals.Distinct().Count()>1,id+" noise");
   s.Change("delay");int old=s.current.seq;pump(14);
   Require(s.current.seq==old,id+" early under delay");
   pump(40);Require(s.current.valid&&s.current.delivered-s.current.time>=.08495,id+" delay");
   s.Change("ok");pump(46);Near(read(),baseline,1,"restore "+id);
   Require(new Sensor(d,32,c,scene).current.seq==0,id+" reset");
   Note("{0} Δ{1:F2} / variation {2:F2} / delayed OK",d.id,offset,vals.Max()-vals.Min());
  }
 }
 static void Ablation(){
   var c=Flat();var car=Still(c);car.x=.38;car.y=1.6;
   var pilot=new Pilot();var e=Empty(c);var field=new Field(c.map);
   foreach(string id in new[]{"eye","coilL","ir1","tof","imu","echoL","rearL"}){
     var d=D(c,id);d.pitch=d.roll=d.yaw=0;
     car.w=0;car.wheels[2].theta=0;
     var gl=field.gates[0];
     double dist=d.kind=="camera"?.33:.11;
     var origin=new Mount(car,c.car,d).origin;
     e.panels=new Target[0];e.field.posts=new Post[0];
     var a=Observe(c,d,e,car,3,null);
     if(d.kind=="camera")e.field.posts=new[]{new Post{x=origin.x+dist,y=origin.y-.03,h=.2,r=.07}};
     else e.panels=new[]{new Target(origin+new V3(dist,0,0),new V3(-1,0,0),1,.4,.92,0xeef3ee)};
     if(d.kind=="imu")car.w=45*Num.Rad;
     if(d.kind=="encoder")car.wheels[2].theta=2.5;
     var b=Observe(c,d,e,car,d.kind=="encoder"?1:3,gl);
     var sa=pilot.Control(new[]{a},1);var sb=pilot.Control(new[]{b},1);
     double delta=Math.Abs(sa.speed-sb.speed)+Math.Abs(sa.steer-sb.steer)+Math.Abs(sa.fan-sb.fan);
     Require(delta>.000001,id+" response");
     if(id=="eye"){
       var no=pilot.Control(new Observation[0],1);
       Require(Math.Abs(no.steer-sb.steer)>10,"no-camera contrast");
     }
     Note("{0} {1:F3}m/s {2:F2}deg -> {3:F3}m/s {4:F2}deg",id,sa.speed,sa.steer,sb.speed,sb.steer);
   }
 }
}

