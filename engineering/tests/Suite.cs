// Deterministic unit acceptance independent of the UI, game engine, rendering and wall clock.
using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using Needle;

partial class Suite {
 static string mode;
 static int total,fail;
 static readonly List<object> rows=new List<object>();
 static readonly List<string> details=new List<string>();
 static void Require(bool v,string reason){if(!v)throw new Exception(reason);}
 static void Near(double a,double b,double d,string label){Require(!(double.IsNaN(a)||double.IsNaN(b))&&Math.Abs(a-b)<=d,label+" expected "+b+" got "+a+" limit "+d);}
 static void Note(string format,params object[] data){details.Add(string.Format(System.Globalization.CultureInfo.InvariantCulture,format,data));}
 static void Test(string id,Action f){
   details.Clear();total++;bool ok=true;
   try{f();}catch(Exception ex){ok=false;fail++;details.Add(ex.ToString());}
   string name=mode+" "+id;
   Console.WriteLine((ok?"PASS ":"FAIL ")+name+" "+string.Join(" | ",details));
   rows.Add(new{name=name,pass=ok,measurements=details.ToArray()});
 }
 static Config Preset(){return Json.Get<Config>(File.ReadAllText("work/plugin/models/NeedleMini/"+mode+".json"));}
 static Config Flat(){
   Config c=Preset();
   c.map.objects=c.map.objects.Where(e=>e.type=="start"||e.type=="gate").ToArray();
   c.camera.blur=0;c.camera.distort=0;c.camera.exposure=c.camera.contrast=1;c.camera.rgb=!c.camera.Line;
   foreach(var d in c.devices){d.noise=d.bias=d.dropout=d.drift=d.delayMs=d.walk=d.phaseMs=0;d.gain=1;}
   return c;
 }
 static Device D(Config c,string id){return c.devices.First(d=>d.id==id);}
 static Optics Empty(Config c) {
   var f=new Field(c.map);f.gates=new Gate[0];f.posts=new Post[0];f.grids=new Patch[0];f.bumps=new Patch[0];
   return new Optics(f){ground=false};
 }
 static Car Still(Config c){
   return new Car{x=c.car.cg,y=c.car.cgy};
 }
 static Mount Place(Device d,Config c){return new Mount(Still(c),c.car,d);}
 static Target Plate(Device d,Config c,double m,double reflectance=.7,int rgb=0xd0d0d0,double width=10,double height=10,double y=0,double z=0) {
    var refp=Place(d,c);return new Target(refp.origin+new V3(m,y,z),new V3(-1,0,0),width,height,reflectance,rgb);
 }
 static Observation Observe(Config c,Device d,Optics scene,Car car=null,int count=1,Gate g=null) {
   var s=new Sensor(d,3,c,scene);int n=0;
   for(;s.delivered<count&&n<5000;)s.Tick(car??Still(c),g,++n);
   Require(s.delivered==count,d.id+" delivery");return s.current;
 }
 static void Clocks(){
  foreach(int v in new[]{29999999,30000000,30000001})Require(CameraSpec.ClockOK(v,0)==(v<=30000000),"frequency limit");
  foreach(int hz in new[]{29999999,30000000,30000001})foreach(int tol in new[]{0,1,50})Trace("clock","target_Hz,ppm,peak_Hz,accepted",hz,tol,hz*(1+tol*1e-6),CameraSpec.ClockOK(hz,tol));
  Require(!CameraSpec.ClockOK(30000000,1),"clock high tolerance");
  Config c=Preset();c.Check();var a=c.camera;
  double nominal=a.clockHz;
  foreach(double hz in a.Line?new[]{2e6,3e6,200000.0,30000000}:new[]{2e6,27000001,30000000}){
    a.clockHz=hz;a.driveHz=hz*(a.Line?2:1);bool rejected=false;
    try{c.Check();}catch(ArgumentException){rejected=true;}Require(rejected,"invalid "+hz);
  }
  foreach(var entry in new[]{
     new double[]{320000,50,0},new double[]{320000,0,1},new double[]{320017,50,1},new double[]{2000000,0,1},new double[]{2000000,1,0},new double[]{1999900,50,1}}){
    var preset=Preset();
    preset.camera.ppm=entry[1];
    if(preset.camera.Line){preset.camera.clockHz=entry[0];preset.camera.driveHz=2*entry[0];}
    else preset.camera.ppm=entry[2]>0?50:51;
    bool accepted=true;try{preset.Check();}catch(ArgumentException){accepted=false;}
    Require(accepted==(entry[2]>0),"camera tolerance "+entry[0]);
    Trace("clock_profile","mode,clock_Hz,drive_Hz,ppm,upper_Hz,expected,accepted",mode,preset.camera.clockHz,preset.camera.driveHz,preset.camera.ppm,preset.camera.driveHz*(1+preset.camera.ppm*1e-6),entry[2]>0,accepted);
  }
  Note("29,999,999 / 30,000,000 / 30,000,001 at 0 ppm = yes/yes/no, 30M+1ppm=no, nominal={0}",nominal);
 }
 static V3 Quadrature(Gate g,V3 x){
   const int n=7000;V3 totalB=new V3();
   for(int j=0;j<4;j++){
      V3 a=g.corners[j],end=g.corners[(j+1)%4],dl=(end-a)*(1.0/n);
      for(int i=0;i<n;i++){
        V3 r=x-(a+dl*(i+.5));totalB+=dl.Cross(r)*(5e-7/Math.Pow(r.Len,3));
      }
   }
   return totalB;
 }
 static void Ledges(){
   Config c=Flat();Field f=new Field(c.map);var b=c.car;
   var link=new Steering(b);var car=Still(c);
   var p=new Pad{x=b.cg,y=b.cgy,l=.004,w=.006,h=.008}; b.pads=new[]{p};
   foreach(int a in new[]{0,37,-151,90})foreach(int s in new[]{-1,1}){
     Gate g=new Gate(new Element{x=1.45,y=1.55,width=.36,height=.36,angle=a});
     f.gates=new[]{g};car.yaw=a*Num.Rad;car.z=car.roll=car.pitch=0;
     foreach(double depth in new[]{-.0002,.00043,.0015,.0021}){
       V2 xy=g.uprights[0]+g.normal*(s*.028);
       car.x=xy.x;car.y=xy.y;p.z=.012+.004-depth;
       double lift=Support.Height(f,b,car,link);
       Near(lift,depth>.002?0:Math.Max(0,depth),1e-9,"ledge lift");
       Trace("support","gate_deg,side,depth_m,adjust_m",a,s,depth,lift);
       xy=g.uprights[0]+g.normal*(s*.035);
       car.x=xy.x;car.y=xy.y;
       Near(Support.Height(f,b,car,link),0,1e-9,"no lift beyond the ledge");
     }
   }
   Note("4 orientations x 2 sides x 4 depths, shallow upper contacts only");
 }
 static void StandardGates(){
   var preset=Preset();var f=new Field(preset.map);
   foreach(var door in f.gates){
     Near(door.w,.27,1e-9,"Q37 small width");Near(door.h,.27,1e-9,"Q37 small height");
   }
   var o=Empty(preset);o.ground=true;
   foreach(double size in new[]{.27,.36})foreach(int heading in new[]{0,45,92,-170}){
     var g=new Gate(new Element{x=1.8,y=1.5,width=size,height=size,angle=heading});
     o.field.gates=new[]{g};
     foreach(var side in new[]{-1,1}){
       foreach(var sample in new[]{(0.0,.004),(.020,.004),(.050,.002),(.080,.0),(.081,.0)}){
         V2 p=g.pos+g.normal*(side*sample.Item1);
         Near(o.field.Height(p),sample.Item2,1e-8,"R22 160 mm sill under tyre");
         Near(.18-o.Cast(new V3(p.x,p.y,.18),new V3(0,0,-1),.30).t,sample.Item2,1e-8,"R22 ramp ray");
       }
       V2 p0=g.pos-g.normal*.20+g.axis*((size*.5-.0005)*side);
       var d=new V3(g.normal.x,g.normal.y,0);
       foreach(double z in new[]{.009,.019,.041,.060,size-.004,size+.0035})
          Require(!o.Cast(new V3(p0.x,p0.y,z),d,.40).Any,"clear square opening even at foot and corner");
       p0+=g.axis*(.002*side);
       Near(o.Cast(new V3(p0.x,p0.y,.09),d,.40).t,.188,1e-8,"24 mm channel");
     }
   }
   Note("270 and 360 mm clear opening, 160 mm approach, 4 mm maximum, four headings");
 }
 static void Doorway(){
   var c=Flat();var f=new Field(c.map);var e=new Optics(f);
   var g=new Gate(new Element{x=1.55,y=1.35,width=.36,height=.36,angle=37});
   f.gates=new[]{g};
   foreach(int s in new[]{-1,1}){
     for(int j=0;j<5;j++){
       double h=new double[]{.010,.016,.035,.145,.355}[j];
       double x=new double[]{.032,.024,.018,.012,.0143}[j];
       var pt=g.uprights[0]-g.normal*(.46*s);
       var ray=new V3(g.normal.x*s,g.normal.y*s,0);
       var hit=e.Cast(new V3(pt.x,pt.y,h),ray,1);
       Near(.46-hit.t,x,1e-8,"gate plane");
       Require(hit.surface==Surface.Gate&&hit.color==(j<3?Gate.Shoe:j==3?Gate.PVC:Gate.Corner),"material");
       Trace("opening","side,height_m,half_depth_m,expected_m,color,incidence",s,h,.46-hit.t,x,hit.color,hit.cos);
     }
     foreach(var dx in new[]{0,.021,.05,.070,.078}){
       var p=g.pos+g.normal*(dx*s)+g.axis*.091;
       var ray=new V3(0,0,-1);
       var hit=e.Cast(new V3(p.x,p.y,.115),ray,.25);
       double height=dx>.080?0:dx<=.020?.004:.004*(.080-dx)/.060;
       Near(.115-hit.t,height,1e-9,"sill occlusion");Near(f.Height(p),height,1e-9,"wheel height");
       Trace("threshold","along_m,terrain_m,range_m,expected_m",dx*s,f.Height(p),.115-hit.t,height);
     }
     var origin=g.pos-g.normal*(s*.5);
     var along=new V3(g.normal.x*s,g.normal.y*s,0);
     var over=e.Cast(new V3(origin.x,origin.y,.369),along,1);
     var through=e.Cast(new V3(origin.x,origin.y,.09),along,1);
     Require(!through.Any&&over.color==Gate.PVC,"free opening and white header");
     Near(over.t,.488,1e-8,"header");
   }
   var flatGate=new Gate(new Element{x=1,y=1.5,width=.36,height=.36,angle=0});
   f.gates=new[]{flatGate};
   var car=Still(c);car.x+=.39;car.y+=1.5;
   var d=D(c,"eye");
   var view=Observe(c,d,e,car);
   Capture("white-channel",view);
   int row=view.height/2;
   int bright=view.pixels.Skip(row*view.width).Take(view.width).Count(v=>v>155);
   Require(bright>=4&&bright<view.width*.1&&view.pixels[row*view.width+view.width/2]<90,"white gate mask "+bright);
   var shifted=Observe(c,d,e,car,1,flatGate);
   Require(view.pixels.SequenceEqual(shifted.pixels),"field status leakage");
   Note("37 deg both directions, 10 depth and 10 threshold references, {0} white pixels. No signal leaked.",bright);
 }
 static void DFT(){
   var c=Flat();var f=new Field(c.map);Gate g=f.gates[0];
   var d=D(c,"coilL");d.tau=0;d.gain=.08;d.demod=true;d.hz=200;
   var cam=Empty(c);var car=Still(c);
   car.x+=g.pos.x-.20-d.x;car.y+=g.pos.y-d.y;
   double x=0;
   foreach(string label in new[]{"normal","reverse","quadrature","minus90","offset","perpendicular","idle","saturated"}){
     d.yaw=label=="reverse"?180:label=="perpendicular"?90:0;
     d.phaseDeg=label=="quadrature"?90:label=="minus90"?-90:0;
     d.bias=label=="offset"?89:0;
     if(label=="saturated")d.gain=50;
     var z=Observe(c,d,cam,car,1,label=="idle"?null:g);
     var a=z.aux;Require(z.valid&&a.Length==72&&z.quality.Length==2&&z.encoding=="ADC12,uT,DFT","representation");
     Near(a[0],150000,0,"carrier");Near(a[1],600000,0,"ADC");Near(z.time-a[2],64/6e5,1e-12,"aperture");
     double I=0,Q=0;
     for(int j=0;j<64;j++){
       double p=2*Math.PI*j*a[0]/a[1],adc=a[8+j];
       Require(adc<=4095&&adc>=0&&Math.Floor(adc)==adc,"ADC12");
       I+=adc*Math.Cos(p)/32;Q-=adc*Math.Sin(p)/32;
       Trace("dft","fixture,n,t_s,adc12,bias,yaw_deg,rx_phase_deg,I,Q,dc,phase_deg,peak,saturation_count,phase_good",label,j,a[2]+j/a[1],adc,d.bias,d.yaw,d.phaseDeg,a[4],a[5],a[3],a[6],z.data[0],a[7],z.quality[1]==0);
     }
     Near(I,a[4],1e-7,"I");Near(Q,a[5],1e-7,"Q");
     if(label=="saturated"){Require(a[7]>0&&z.quality[0]==1&&z.quality[1]==1,"clipped phase");continue;}
     Near(a[3],2048+d.bias,.51,"dc");
     if(label=="idle"||label=="perpendicular"){Require(z.data[0]<=1&&z.quality[1]==1,"no phase");continue;}
     Require(z.quality[0]==0&&z.quality[1]==0,"quality");
     if(label=="normal"){
       x=I;Require(Math.Abs(x)>8,"magnitude");
       var h=new Mount(car,c.car,d);
       Near(I,Quadrature(g,h.origin).Dot(h.axes.x)*1e6*1300*d.gain,.6,"signed field");
     }
     Near(I,x*(label=="reverse"?-1:d.phaseDeg!=0?0:1),.01,"polarity");
     Near(Q,x*(d.phaseDeg/90),.01,"quadrature");
     Near(z.data[0],Math.Abs(x),.01,"peak");
     Near(Math.Cos(a[6]*Num.Rad),I/Math.Abs(x),.001,"cos phase");Near(Math.Sin(a[6]*Num.Rad),Q/Math.Abs(x),.001,"sin phase");
   }
   Note("150 kHz / 600 kS/s, 8 x 64 points, signed peak {0:F0} counts; reversed and phase +/-90, DC rejected, silent/clipped invalid phase",x);
 }
 static void Magnetic(){
   Config c=Flat();var f=new Field(c.map);Gate g=f.gates[0];
   var d=D(c,"coilL");d.tau=0;d.gain=.1;
   var cam=Empty(c);
   double worst=0,raw=0;
   foreach(double r in new[]{.12,.21,.34})foreach(double dy in new[]{-.10,0,.10}){
     V3 point=new V3(g.pos.x-r,g.pos.y+dy,.04815);
     V3 actual=g.Field(point),refB=Quadrature(g,point);
     Require(refB.Len>1e-10,"zero reference");
     worst=Math.Max(worst,(actual-refB).Len/refB.Len);
     var a=Still(c);a.x+=point.x-d.x;a.y+=point.y-d.y;
     var z=Observe(c,d,cam,a,1,g);
     double q=Math.Abs(refB.x)*1e6*1300*d.gain;
     Near(z.data[0],q,.501,"ADC");
     Trace("coil","distance_m,offset_y_m,height_m,axis_yaw_deg,ref_x_uT,ref_y_uT,ref_z_uT,sensed_x_uT,sensed_y_uT,sensed_z_uT,gain,reference_adc,adc,relative_error,valid",
       r,dy,point.z,d.yaw,refB.x*1e6,refB.y*1e6,refB.z*1e6,actual.x*1e6,actual.y*1e6,actual.z*1e6,d.gain,q,z.data[0],Math.Abs(z.data[0]-q)/q,z.valid);
     raw=Math.Max(raw,Math.Abs(z.data[0]-q)/q);
   }
   Require(worst<.05&&raw<.05,"integration error");
   var s1=D(c,"coilL");var s2=D(c,"coilR");s1.gain=s2.gain=.15;s1.tau=s2.tau=0;
   double[] left=new double[2],right=new double[2];
   for(int j=0;j<2;j++){
    var a=Still(c);a.x+=g.pos.x-.2-s1.x;a.y+=g.pos.y+(j==0?-.07:.07);
    left[j]=Observe(c,s1,cam,a,1,g).data[0];right[j]=Observe(c,s2,cam,a,1,g).data[0];
   }
   Near(left[0],right[1],1,"mirror A");Near(left[1],right[0],1,"mirror B");
   var pose=Still(c);pose.x+=g.pos.x-.22-s1.x;pose.y+=g.pos.y+.08;
   var v=g.Field(new Mount(pose,c.car,s1).origin);
   s1.yaw=90;
   Near(Observe(c,s1,cam,pose,1,g).data[0],Math.Abs(v.y)*1300e6*s1.gain,.501,"axis");
   s1.yaw=0;s1.gain=100;s1.tau=.012;var sensor=new Sensor(s1,7,c,cam);
   int n=0;
   for(;n<100;){sensor.Tick(pose,g,++n);CoilTrace(n,sensor,1);}
   Near(sensor.current.data[0],4095,0,"saturation");
   for(;n<200;){sensor.Tick(pose,null,++n);CoilTrace(n,sensor,0);}
   Near(sensor.current.data[0],0,1,"shutdown");
   for(;n<300;){sensor.Tick(pose,f.gates[2],++n);CoilTrace(n,sensor,3);}
   Require(sensor.current.data[0]!=4095,"gate selection");
   Note("9 points, max vector error={0:E3}, max ADC relative error={1:P3}, mirrored={2}/{3}",worst,raw,left[0],left[1]);
 }
 static void Ranging(){
   Config c=Flat();var d=D(c,"tof");var e=Empty(c);var car=Still(c);
   d.yaw=d.pitch=d.roll=0;d.rejectMixed=false;d.range=3.5;
   double high=0;
   foreach(int n in new[]{1,4,8}){
     d.zones=n;d.hz=n==8?15:60;
     foreach(double m in new[]{.25,.5,1,2}){
      e.panels=new[]{Plate(d,c,m)};
      var z=Observe(c,d,e);
      Require(z.data.Length==n*n&&z.valid&&z.quality.All(x=>x==0),"count");
      for(int j=0;j<n*n;j++){
        double ux=(2*(j%n)+1-n)*Math.Tan(Num.Rad*d.beam/2)/n;
        double uy=(n-2*(j/n)-1)*Math.Tan(Num.Rad*d.beam/2)/n;
        double refMM=1000*m*Math.Sqrt(1+ux*ux+uy*uy);
        high=Math.Max(high,Math.Abs(z.data[j]-refMM));
        Trace("tof","size,axis_mm,row,col,ref_mm,data_mm,error_mm,quality,strength,seq,sample_s,delivered_s",n,m*1000,j/n,j%n,refMM,z.data[j],z.data[j]-refMM,z.quality[j],z.aux[j],z.seq,z.time,z.delivered);
      }
     }
     e.panels=new Target[0];var no=Observe(c,d,e);Points("empty",no,n);
     Require(!no.valid&&no.data.All(x=>x==-1)&&no.status=="no_echo","empty scene");
   }
   Require(high<=5,"plane distance");
   e.panels=new[]{Plate(d,c,1),Plate(d,c,.35,.7,0xffffff,.25,1,.125)};
   var occ=Observe(c,d,e);Points("left",occ,8);
   Require(occ.data[3*8]<500&&occ.data[3*8+7]>950,"left occlusion");
   d.y+=.25;
   var right=Observe(c,d,e);Points("right",right,8);
   Require(right.data[3*8+7]<500&&right.data[3*8]>950,"mount displacement");
   d.y=0;d.zones=1;d.rejectMixed=true;
   e.panels=new[]{Plate(d,c,1),Plate(d,c,.4,.7,0,.01,.2)};
   var mix=Observe(c,d,e);Points("mixed",mix,1);Require(!mix.valid&&mix.quality[0]==4,"mixed");
   d.rejectMixed=false;Near(Observe(c,d,e).data[0],400,1,"nearest axial");
   e.panels=new[]{Plate(d,c,4)};var far=Observe(c,d,e);Points("far",far,1);Require(!far.valid&&far.status=="range"&&far.data[0]<0,"range");
   e.panels=new[]{Plate(d,c,.01)};Require(Observe(c,d,e).status=="blind","blind");
   Note("1/16/64 zones at 250/500/1000/2000mm, max error {0:F4}mm; occlusion, blind, mixed, range, no echo",high);
 }
 static void OptionalIMU(){
    var c=Flat();var d=D(c,"imu");var e=Empty(c);var car=Still(c);
    d.yaw=d.pitch=d.roll=0;d.accelOnly=true;
    var z=Observe(c,d,e,car);
    Require(z.encoding=="g"&&z.data.Length==3&&z.aux[0]==2,"acceleration-only type");
    Near(z.data[2],1,.0001,"static g");
    d.accelOnly=false;d.magnetometer=true;d.magNoise=0;
    d.earthX=24;d.earthY=-2;d.earthZ=-44;d.hardX=1.4;d.hardY=-1;
    for(int deg=0;deg<=360;deg+=30){
      car.yaw=deg*Num.Rad;
      var obs=Observe(c,d,e,car);
      Require(obs.valid&&obs.data.Length==9&&obs.quality.Length==9,"flux count");
      Trace("nine_axis","yaw_deg,bx_uT,by_uT,bz_uT",deg,obs.data[6],obs.data[7],obs.data[8]);
      Near(obs.data[6],24*Math.Cos(car.yaw)-2*Math.Sin(car.yaw)+1.4,.00001,"Bx");
      Near(obs.data[7],-24*Math.Sin(car.yaw)-2*Math.Cos(car.yaw)-1,.00001,"By");
      Near(obs.data[8],-44,.00001,"Bz");
    }
    d.magLimit=15;z=Observe(c,d,e,car);
    Require(z.quality[8]==1&&z.data[8]==-15,"flux clips");
    d.gyroOnly=true;
    bool reject=false;try{c.Check();}catch(ArgumentException){reject=true;}
    Require(reject,"conflicting modes");
    Note("3-axis acceleration only, 9-axis flux rotated 13 azimuths with hard-iron offsets and saturation");
 }
 static void ShortLine(){
    var c=Flat();var s=c.camera;s.shortLine=true;s.driveHz=s.clockHz=500000;
    var d=D(c,"eye");c.Check();var e=Empty(c);
    e.panels=new[]{Plate(d,c,.4,.65,0x808080)};
    var o=Observe(c,d,e);
    Require(o.encoding=="TSL_Y8"&&o.pixels.Length==128&&o.height==1&&o.raw.Length==128,"short array profile");
    Require(o.pixels.SequenceEqual(o.raw)&&o.pixels.Min()>100,"128 active values");
    Near(o.aux[4]-o.aux[3],129.0/500000,1e-9,"129th release");
    Near(o.aux[3]-o.aux[2],.005-18.0/500000,1e-9,"integration");
    Require(o.delivered>=o.aux[4],"early 128");
    Capture("tsl-gray",o);
    foreach(double hz in new double[]{20000,30000,500000,7999000,8000000,8000100}){
      s.driveHz=s.clockHz=hz;
      bool good=true;try{s.Check();}catch(ArgumentException){good=false;}
      Require(good==(hz>=30000&&hz<8000000),"short clock guard");
      Trace("tsl","hz,ppm,accepted",hz,s.ppm,good);
    }
    Note("128 pixels, release at 129, 4.964 ms integration at 500 kHz, 5 ms period");
 }
 static void FitDrive(){
    var c=Flat();var f=new Field(c.map);var p=c.physics;
    p.zeroDeg=1.2;p.leftGain=1.08;p.rightGain=.89;p.rollRadius=.0155;
    c.Check();
    var engine=new Drive(c,f,new FreeSpace());
    foreach(double deg in new double[]{0,.1,15,-15,32,-32,0}){
     var input=new Input(.22,deg,.4);
     for(int i=0;i<250;i++)engine.Step(input);
     var car=engine.car;
     var wanted=Num.Clip(p.zeroDeg+(Math.Abs(deg)<p.deadDeg?0:deg)*(deg<0?p.rightGain:p.leftGain),-c.car.limit,c.car.limit);
     Near(car.servo*Num.Deg,wanted,.001,"calibrated steering stop");
     Near(car.wheels[2].spin*p.rollRadius,car.wheels[2].v,1e-7,"tire speed");
     Trace("calibrated_drive","command_deg,predicted_deg,actual_deg,wheel_rad_s,v_m_s,roll_radius_m,geometry_m",deg,wanted,car.servo*Num.Deg,car.wheels[2].spin,car.wheels[2].v,p.rollRadius,c.car.r);
     Near(c.car.r,.016,1e-8,"unchanged geometric tire");
    }
    Note("trim +1.2 deg, gains 1.08/0.89, +/- limits, rolling 15.5 mm independent of nominal 16 mm geometry");
 }
 static void ReturnLayers(){
   var c=Flat();var d=D(c,"tof");var e=Empty(c);d.dualReturn=true;
   d.yaw=d.pitch=d.roll=0;d.zones=1;
   foreach(double width in new[]{.008,.038,.35}){
     e.panels=new[]{Plate(d,c,1),Plate(d,c,.4,.75,0,width,.8)};
     var o=Observe(c,d,e);
     Trace("two_returns","aperture_m,primary_mm,q0,strength0,secondary_mm,q1,strength1",width,o.data[0],o.quality[0],o.aux[0],o.data[1],o.quality[1],o.aux[1]);
     Near(o.data[0],400,1,"near target");
     Require(o.valid&&o.quality[0]==0,"primary hit");
     if(width<.1)Require(o.quality[1]==0&&o.data[1]>990&&o.data[1]<1040&&o.aux[1]>0,"second return");
     else Require(o.quality[1]==1&&o.data[1]==-1&&o.aux[1]==0,"opaque blocker");
   }
   foreach(int n in new[]{4,8}){
     d.zones=n;
     e.panels=new[]{Plate(d,c,1)};
     var o=Observe(c,d,e);
     Require(o.data.Length==2*n*n&&o.quality.Length==o.data.Length&&o.aux.Length==o.data.Length,"two planes");
     Require(o.quality.Take(n*n).All(q=>q==0)&&o.quality.Skip(n*n).All(q=>q==1),"no ghost echoes");
   }
   d.rejectMixed=true;
   bool rejected=false;try{d.Check(c.camera);}catch(ArgumentException){rejected=true;}Require(rejected,"reject and split");
   Note("narrow 400 mm obstacle / 1 m plate separated, fully opaque surface yields only one return");
 }
 static void EncoderForms(){
    var c=Flat();var e=Empty(c);var d=D(c,"rearL");d.counts=64;d.ratio=2.5;
    foreach(int modeID in new[]{0,1,2,3}){
      var car=Still(c);d.decoder=modeID;var s=new Sensor(d,9,c,e);double p=0;
      for(int j=1;j<=320;j++){
        int dir=j<=160?1:-1;
        p+=dir;
        car.wheels[2].theta=p*2*Math.PI/(d.ratio*d.counts);
        s.Tick(car,null,j);
        var o=s.current;
        Trace("encoder_interfaces","mode,tick,angle,total,delta,sign,rad_s,a,b",modeID,j,car.wheels[2].theta,o.data[0],o.data[1],o.data[2],o.data[3],o.aux[1],o.aux[2]);
        Near(o.data[0],modeID==2?j:p,0,"cumulative pulses");
        Near(o.data[1],modeID==2?1:dir,0,"directional pulses");
        Near(o.data[2],modeID==2?0:dir,0,"signal direction");
        Near(o.data[3],(modeID==2?1:dir)*2*Math.PI/.005/160,.001,"wheel speed");
        if(modeID==0){
          int phase=((int)p)&3;
          Near(o.aux[1]*2+o.aux[2],new int[]{0,1,3,2}[phase],0,"A/B Gray code");
        }else if(modeID==1)Near(o.aux[2],dir,0,"direction line");
        else if(modeID==3)Near(o.aux[1],p%64,0,"absolute code");
      }
    }
    d.decoder=0;d.missRate=.1;d.counts=1000;d.ratio=1;
    var a=new Sensor(d,9,c,e);var b=new Sensor(d,9,c,e);var wheel=Still(c);
    for(int i=1;i<=2000;i++){
      wheel.wheels[2].theta=i*Math.PI*.01;
      a.Tick(wheel,null,i);b.Tick(wheel,null,i);
      Require(a.current.data.SequenceEqual(b.current.data),"pulse noise repeat");
    }
    Near(a.current.data[0],9000,160,"pulse-loss distribution");
    double last=a.current.data[0];
    d.missRate=1;wheel.wheels[2].theta+=10;
    a.Tick(wheel,null,2001);Near(a.current.data[0],last,0,"all missed");
    d.missRate=0;
    a.Tick(wheel,null,2002);Near(a.current.data[0],last,0,"no catch-up on zero speed");
    Note("A/B, direction, unsigned Hall, wrapped magnetic at 2.5:1. 10k pulse test 10% miss kept={0}",last);
 }
 static void TofTiming(){
   Config c=Flat();var d=D(c,"tof");var e=Empty(c);var car=Still(c);
   d.pitch=d.roll=d.yaw=0;d.noise=8;d.delayMs=17.5;
   e.panels=new[]{Plate(d,c,1)};
   foreach(int n in new[]{1,4,8}){
    d.zones=n;d.hz=n==8?15:60;
    var s=new Sensor(d,11,c,e);var refS=new Sensor(d,11,c,e);
    double maxDelay=0;int count=0,old=0;
    for(int j=1;j<=2200;j++){
      s.Tick(car,null,j);refS.Tick(car,null,j);
      if(!s.current.fresh)continue;
      Require(s.current.data.SequenceEqual(refS.current.data),"seed");
      Require(s.current.seq>old,"sequence");old=s.current.seq;
      double l=(s.current.delivered-s.current.time)*1000-d.delayMs;
      Require(l>=-.0001&&l<=5.0001,"late or early");
      maxDelay=Math.Max(maxDelay,l);
      Trace("tof_timing","size,rate_Hz,tick,seq,sample_s,delivery_s,delay_ms,residual_ms,peak_queue,mm0,repeat0,valid,status",n,d.hz,j,s.current.seq,s.current.time,s.current.delivered,d.delayMs,l,s.peak,s.current.data[0],refS.current.data[0],s.current.valid,s.current.status);
      if(j>200)count++;
    }
    Near(count,d.hz*10,1,"10s rate");
    int seq=s.current.seq;
    s.Change("freeze");for(int j=2201;j<=2260;j++)s.Tick(car,null,j);
    Require(!s.current.valid&&!s.current.fresh&&seq==s.current.seq&&s.current.age>=295,"freeze");
    s.Change("ok");for(int j=2261;j<=2320;j++)s.Tick(car,null,j);
    Require(s.current.valid&&s.current.seq>seq,"recover");
    Note("{0}x{0}: {1} /10s, max delivery quantization {2:F4}ms, queue {3}",n,count,maxDelay,s.peak);
   }
 }

 static void Photo(){
   var c=Flat();var d=D(c,"ir1");d.yaw=d.pitch=d.roll=0;d.range=1;
   var e=Empty(c);var car=Still(c);
   var values=new List<double>();
   foreach(double v in new[]{.03,.25,.85}){
     e.panels=new[]{Plate(d,c,.1,v)};
     var sample=Observe(c,d,e);Opto("target "+v,d,c,sample);values.Add(sample.data[0]);
   }
   Require(values[0]<values[1]&&values[1]<values[2],"reflectance");
   d.emitter=false;
   var off=Observe(c,d,e);Opto("emitter off",d,c,off);Near(off.data[0],off.data[2],1,"ambient");
   c.light=2;var brighter=Observe(c,d,e);Opto("double ambient",d,c,brighter);Require(brighter.data[0]>off.data[0]&&brighter.data[0]<values[2],"ambient and source");
   d.emitter=true;d.gain=9;var sat=Observe(c,d,e);Opto("sat",d,c,sat);Near(sat.data[0],4095,0,"saturation");
   c.light=1;d.gain=1;
   var s=new Sensor(d,12,c,e);
   int tick=0;
   d.threshold=1000;d.hysteresis=160;
   foreach(int signal in new[]{990,1090,1020,915,965}){
    d.bias=signal-values[2];for(int j=0;j<2;j++)s.Tick(car,null,++tick);
    Near(s.current.data[0],signal,1,"adc");Opto("sweep",d,c,s.current);
    Near(s.current.data[1],signal==1090||signal==1020?1:0,0,"threshold hysteresis");
   }
   d.bias=0;d.pitch=-90;
   var o=Place(d,c).origin;
   e.panels=new[]{new Target(new V3(o.x,o.y,0),new V3(0,0,1),1,1,.75,0xffffff)};
   d.near=.001;var a1=Observe(c,d,e);Opto("surface",d,c,a1);double v1=a1.data[0];d.z+=.1;var a2=Observe(c,d,e);Opto("raised",d,c,a2);double v2=a2.data[0];
   Require(v1>v2,"height");
   d.pitch=-48;var a3=Observe(c,d,e);Opto("tilted",d,c,a3);double v3=a3.data[0];Require(v3<v2,"angle");
   d.pitch=d.yaw=d.roll=0;d.z=.06;d.beam=4;
   d=D(c,"ir2");d.pitch=d.yaw=d.roll=0;d.z=.06;d.beam=4;
   d.y=.075;var other=D(c,"ir1");other.y=-.075;
   var bank=new Bank(c,new Field(c.map));bank.scene.ground=false;bank.scene.field.gates=new Gate[0];
   bank.scene.panels=new[]{Plate(d,c,.12,.9,0xffffff,.035,.05),Plate(other,c,.12,.9,0xffffff,.035,.05)};
   bank.Tick(car,null,1);bank.Tick(car,null,2);
   for(int i=0;i<c.devices.Length;i++)if(c.devices[i].kind=="photo")Opto("two targets",c.devices[i],c,bank.latest[i]);
   int one=Array.FindIndex(c.devices,q=>q.id=="ir1"),two=Array.FindIndex(c.devices,q=>q.id=="ir2");
   double prior=bank.latest[one].data[0];Near(prior,bank.latest[two].data[0],1,"independent array");
   bank.scene.panels=new[]{Plate(other,c,.12,.9,0xffffff,.035,.05)};
   bank.Tick(car,null,3);bank.Tick(car,null,4);
   for(int i=0;i<c.devices.Length;i++)if(c.devices[i].kind=="photo")Opto("one target",c.devices[i],c,bank.latest[i]);
   Near(prior,bank.latest[one].data[0],1,"neighbour");Require(bank.latest[two].data[0]<prior*.3,"missing target");
   Note("dark/mid/white={0}, off={1}, raised light={2}, height/angle={3}/{4}/{5}",string.Join(",",values),off.data[0],brighter.data[0],v1,v2,v3);
 }
 static void Inertial(){
   var c=Flat();Device d=D(c,"imu");var e=Empty(c);
   d.yaw=d.roll=d.pitch=0;d.x=c.car.cg;d.y=c.car.cgy;d.z=c.car.cgz;
   double worst=0;
   for(int i=0;i<3;i++)foreach(int sign in new[]{-1,1}){
     var body=Still(c);
     if(i==0)d.pitch=sign*90;
     if(i==1)d.roll=sign*90;
     if(i==2)d.roll=sign==1?0:180;
     var z=Observe(c,d,e,body);
     Imu("static",d,body,z);double len=Math.Sqrt(z.data.Skip(3).Sum(x=>x*x));
     worst=Math.Max(worst,Math.Abs(len-1));
     Near(len,1,.02,"static");
     Near(z.data[3+i],sign,.00001,"orientation");
     d.roll=d.pitch=0;
     if(i==0)body.rollRate=sign*Math.PI*.5;
     if(i==1)body.pitchRate=-sign*Math.PI*.5;
     if(i==2)body.w=sign*Math.PI*.5;
     z=Observe(c,d,e,body,4);Imu("turn",d,body,z);
     Near(z.data[i],sign*90,.5,"turntable");
   }
   var stationary=Still(c);stationary.ax=3;stationary.ay=-2;stationary.az=1;
   var acc=Observe(c,d,e,stationary);Imu("linear",d,stationary,acc);Near(acc.data[3],3/Num.G,1e-6,"acceleration");Near(acc.data[4],-2/Num.G,1e-6,"deceleration");
   d.range=110;d.bias=3;d.drift=5;
   stationary.w=90*Num.Rad;
   var z1=Observe(c,d,e,stationary,200);Imu("drift",d,stationary,z1);
   Near(z1.data[2],98,1e-5,"bias drift");d.range=50;
   var z2=Observe(c,d,e,stationary);Imu("saturation",d,stationary,z2);Near(z2.data[2],50,1e-7,"gyro saturation");Require(z2.quality[2]==1,"overflow flag");
   stationary.ax=5*Num.G;d.accelG=2;
   Near(Observe(c,d,e,stationary).data[3],2,1e-6,"acc limit");
   d.gyroOnly=true;Require(Observe(c,d,e,stationary).data.Length==3,"gyro only");
   Note("six faces max error={0:F7}g, three axes +/-90deg/s, 1s drift={1}deg/s, limited={2}",worst,z1.data[2],z2.data[2]);
 }
 static void Sonar(){
   var c=Flat();var e=Empty(c);var d=D(c,"echoL");
   d.yaw=d.pitch=d.roll=0;d.beam=20;d.range=3;
   double distance=0,ttl=0;
   foreach(double m in new[]{.25,.5,1,2}){
    e.panels=new[]{Plate(d,c,m)};
    var v=Observe(c,d,e);Acoustic("axial",d,v,m);Require(v.valid,"sonar return");
    distance=Math.Max(distance,Math.Abs(v.data[0]-1000*m));ttl=Math.Max(ttl,Math.Abs(v.data[1]-m*2e6/d.air));
    Require(v.delivered+1e-8>=v.aux[1],"early pulse");
   }
   Near(distance,0,5,"sonar range");Near(ttl,0,1,"timer");
   e.panels=new[]{Plate(d,c,.01)};Require(Observe(c,d,e).status=="blind","blind");
   e.panels=new[]{Plate(d,c,4)};Require(Observe(c,d,e).status=="timeout","timeout");
   e.panels=new Target[0];Require(Observe(c,d,e).status=="no_echo","empty");
   e.panels=new[]{Plate(d,c,1,.8,0,.09,.11,.21)};
   d.beam=7;Require(!Observe(c,d,e).valid,"narrow");
   d.beam=24;Require(Observe(c,d,e).valid,"wide");
   d.beam=8;e.panels=new[]{new Target(Place(d,c).origin+new V3(1,0,0),new V3(-.42,.9,0),1,2,.9,0)};
   Require(Observe(c,d,e).status=="oblique","tilted target");
   e.panels=new[]{Plate(d,c,.45),Plate(d,c,.91)};Near(Observe(c,d,e).data[0],450,1,"occlusion");
   var a=D(c,"echoR");a.yaw=0;a.phaseMs=33.33;
   c.devices=new[]{d,a};
   foreach(bool stagger in new[]{false,true}){
     a.phaseMs=stagger?33.33:0;
     var bank=new Bank(c,new Field(c.map));
     bank.scene.ground=false;bank.scene.panels=new[]{Plate(d,c,1)};bank.scene.field.gates=new Gate[0];
     for(int j=1;j<=230;j++)bank.Tick(Still(c),null,j);
     for(int j=0;j<2;j++)Acoustic(stagger?"stagger":"interference",c.devices[j],bank.latest[j],1);
     Require(bank.latest.All(x=>stagger?x.valid:x.status=="interference"),"stagger independence");
     if(stagger)Near(bank.latest[0].time-bank.latest[1].time,0,.034,"stagger gap");
   }
   Note("distance error={0:F4}mm, pulse error={1:F4}us, stagger 33.33ms OK, synchronous interference flagged",distance,ttl);
 }
 static void Encoder(){
  var c=Flat();var e=Empty(c);
  foreach(int side in new[]{0,1}){
   var d=D(c,side==0?"rearL":"rearR");var s=new Sensor(d,22,c,e);var car=Still(c);
   int tick=0;double peak=0;
   foreach(int direction in new[]{1,-1}){
    for(int j=0;j<2000;j++){
     car.wheels[side+2].theta+=direction*Math.PI/100;
     s.Tick(car,null,++tick);
     var o=s.current;
     WheelLog(d,car,tick,"spin",o);Require(o.data[2]==direction,"encoder sign");
     peak=Math.Max(peak,Math.Abs(o.data[0]-car.wheels[side+2].theta/(2*Math.PI)*d.counts));
    }
    Near(car.speed,0,0,"chassis stationary");
    Near(s.current.data[0],direction==1?10*d.counts:0,1,"ten turns");
    for(int j=0;j<25;j++){s.Tick(car,null,++tick);WheelLog(d,car,tick,"stop",s.current);Near(s.current.data[1],0,0,"static pulses");}
   }
   for(int j=0;j<256;j++){car.wheels[side+2].theta+=2*Math.PI/(d.counts*16);s.Tick(car,null,++tick);WheelLog(d,car,tick,"creep",s.current);}
   Near(s.current.data[0],16,1,"creep");Near(peak,0,.501,"quantization");
   Note("{0}: 10+10 reverse, max residual={1:F4} pulse, steady no counts, free spinning OK",d.id,peak);
  }
 }

 static double Center(Observation o,double bg,int channel){
   int off=o.height/2*o.width,lo=int.MaxValue,hi=-1;
   for(int j=0;j<o.width;j++){
    if(o.pixels[off+j]>bg){lo=Math.Min(lo,j);hi=j;}
   }
   return hi<0?double.NaN:(lo+hi+1)*.5;
 }
 static void Shutter(){
   var c=Flat();var d=D(c,"eye");var m=Place(d,c);var a=Still(c);var e=Empty(c);
   bool line=c.camera.Line;int w=line?1500:320,row=line?0:120;
   double focal=.5*w/Math.Tan(.5*c.camera.fov*Num.Rad);
   const double distance=.12,velocity=3.1;
   double center=line?-.0005:-.020+.0016+.01664*row/240.0;
   e.panels=new[]{Plate(d,c,distance,1,0xffffff,3,1,-1.5,0),Plate(d,c,1,1,0x000000)};
   c.camera.blur=0;var still=Observe(c,d,e);
   c.camera.blur=1;var stillFull=Observe(c,d,e);
   Require(still.pixels.SequenceEqual(stillFull.pixels),"static resolution");
   a.vy=velocity;a.y-=velocity*center;
   var moving=Observe(c,d,e,a);Capture("shutter-edge",moving);
   c.camera.blur=0;var sharp=Observe(c,d,e,a);Capture("shutter-fast",sharp);
   int steps=line?5:3;
   Near(moving.aux.Last(),steps,0,"quadrature");
   Near(moving.aux[moving.aux.Length-2],.001,1e-10,"shutter");
   int mixed=0,worst=0;
   for(int x=0;x<w;x++){
     double dist=(w*.5-x-.5)*distance/focal;
     int count=0;
     for(int i=0;i<steps;i++)if(dist+velocity*((i+.5)/steps-.5)*.001<=0)count++;
     int expected=(int)Math.Round(255.0*count/steps),obs=moving.pixels[row*w+x];
     if(expected!=0&&expected!=255)mixed++;
     worst=Math.Max(worst,Math.Abs(expected-obs));
     int fast=sharp.pixels[row*w+x];
     Require(fast<3||fast>=252,"instantaneous edge");
     if(Math.Abs(w*.5-x)<24)Trace("shutter","col,row,taps,relative_speed_m_s,window_s,reference_luma,actual_luma,instantaneous,err",x,row,steps,velocity,.001,expected,obs,fast,obs-expected);
   }
   Require(mixed>=2&&worst<=2,"timed edge "+mixed+" worst "+worst);
   // Moving a column left must match moving the whole camera right, exactly.
   e.panels=new Target[0];var p=new Post{x=m.origin.x+.23,y=m.origin.y+.02,h=.2,r=.045};
   e.field.posts=new[]{p};c.camera.blur=1;
   var car=Still(c);car.vy=-velocity;
   var fromCar=Observe(c,d,e,car);
   car.vy=0;p.vy=velocity;var fromPost=Observe(c,d,e,car);
   Require(fromCar.pixels.Zip(fromPost.pixels,(u,v)=>Math.Abs(u-v)).Max()<=1,"relative motion");
   Capture("shutter-column",fromPost);
   // Stops within one field. The last state is at rest, the exposure must include the preceding positions.
   var v0=Still(c);v0.yaw=Math.PI-.01;p.vy=0;
   for(int k=0;k<=7;k++){p.y=m.origin.y+.01*Math.Min(k,5);v0.yaw=k==6?Math.PI-.01:-Math.PI+.01;e.Remember(v0);}
   var snap=new Optics.Exposure();e.At(snap,v0,c.car,d,-.0025);
   Near(snap.camera.axes.x.x,-1,1e-8,"shortest yaw");Near(snap.posts[0].y,m.origin.y+.05,1e-9,"rest after impact");
   e.At(snap,v0,c.car,d,-.0175);Near(snap.posts[0].y,m.origin.y+.035,1e-9,"pre-stop history");
   Near(snap.camera.axes.x.x,-Math.Cos(.01),1e-8,"historical orientation");
   Note("1 ms integration, {0} samples, {1} mixed edge pixels, max luma deviation {2}, static unchanged, relative motion and stop match",steps,mixed,worst);
 }
 static void PalOutput(){
   var c=Flat();var d=D(c,"eye");var e=Empty(c);
   e.panels=new[]{Plate(d,c,1,1,0xe24d25,.217,.196,.14,-.06)};
   var baseline=Observe(c,d,e);
   foreach(int width in new[]{80,160,320}){
     c.camera.palWidth=width;
     c.Check();
     var o=Observe(c,d,e);
     int h=width*3/4,block=320/width;
     Require(o.width==width&&o.height==h&&o.data[0]==width&&o.data[1]==h,"selected PAL output dimensions");
     Require(o.pixels.Length==width*h&&o.colors.Length==width*h*3,"gray and RGB payloads");
     Require(o.preview.SequenceEqual(baseline.preview)&&o.raw.SequenceEqual(baseline.raw)&&o.aux.SequenceEqual(baseline.aux),"legacy image, line waveform and timing");
     if(width==80)Require(o.pixels.SequenceEqual(o.preview),"80 output equals compatible thumbnail");
     for(int y=0;y<h;y++)for(int x=0;x<width;x++){
       int sum=0;
       for(int j=y*block;j<(y+1)*block;j++)for(int i=x*block;i<(x+1)*block;i++)sum+=baseline.pixels[j*320+i];
       Require(o.pixels[y*width+x]==Math.Round(sum/(double)(block*block),MidpointRounding.AwayFromZero),"full-view area average");
     }
   }
   c.camera.palWidth=120;
   try{c.Check();}catch(ArgumentException){Note("80/160/320 PAL outputs, unchanged 27 MHz waveform, 80 x 60 compatibility");return;}
   throw new Exception("unexpected PAL width accepted");
 }
 static void Camera(){
   var c=Flat();var e=Empty(c);var d=D(c,"eye");bool line=c.camera.Line;
   var m=Place(d,c);var pose=Still(c);var clock=c.camera;
   int w=line?1500:320,h=line?1:240;
   double focal=.5*w/Math.Tan(clock.fov*Num.Rad*.5);
   var err=new List<double>();
   foreach(int target in new[]{0,32,64,96,128,160,192,224,252}){
     e.panels=new[]{Plate(d,c,1,1,target*0x010101)};
     var image=Observe(c,d,e);
     Require(image.valid&&image.pixels.Length==w*h&&image.height==h&&image.width==w,"shape");
     double v=target;
     double diff=image.pixels.Max(value=>Math.Abs(value-v));
     Trace("gray","nominal,decoded_mean,max_error,read_start_s,read_end_s,delivery_s,valid",v,image.pixels.Average(x=>(double)x),diff,image.aux[line?3:2],image.aux[4],image.delivered,image.valid);
     if(target==128||target==0||target==252) Capture("gray-"+target,image);
     Require(diff<=(line?1:.02*255),"linear response");
     if(line){
      Require(image.raw.Length==1546&&image.raw.Skip(32).Take(1500).SequenceEqual(image.pixels),"dummy isolation");
      Near(image.aux[4]-image.aux[3],1546.0/clock.clockHz,1e-8,"readout");
      Require(image.delivered>=image.aux[4],"readout latch");
     }else{
      Require(image.preview.Length==4800&&image.colors.Length==230400&&image.raw.Length==1728,"RGB and compatible frame");
      Require(image.raw.Take(127).All(k=>k==0)&&image.raw[127]==76&&image.raw[1727]==76,"line sync");
      Require(image.raw.Skip(284).Take(1404).Max(k=>Math.Abs((k-76)/.7-target))<4,"composite grayscale");
      Near(image.aux[4]-image.aux[2],.04,1e-8,"paired field");
      Near(image.aux[3]-image.aux[2],.02,1e-8,"first field");
     }
   }
   if(line){
    foreach(double x in new[]{-.385,-.2,-.017,0,.12,.177,.36}){
     e.panels=new[]{Plate(d,c,1,1,0xffffff,3,1,x-1.5,0)};
     var z=Observe(c,d,e);
     int j=Array.FindIndex(z.pixels,vv=>vv>=190);
     double expected=w*.5-x*focal;Near(j,expected,1,"edge pixel");
     Trace("targets","left_m,up_m,ideal_col,ideal_row,column,row,error_px",x,0,expected,0,j,0,Math.Abs(j-expected));
     if(x==.12)Capture("edge",z);err.Add(j-expected);
    }
    e.panels=new[]{Plate(d,c,1,1,0xffffff,.3,.025,0,.1)};
    Require(Observe(c,d,e).pixels.Max()<60,"out of plane");
    d.pitch=Math.Atan(.1)*Num.Deg;
    Require(Observe(c,d,e).pixels.Max()>225,"pitch");
    d.pitch=0;
    Note("1500 active, 1546 clocks, 7 subpixel edges worst {0:F4}px",err.Max(x=>Math.Abs(x)));
   }else{
    foreach(double x in new[]{-.375,-.095,.17,.4})foreach(double y in new[]{-.25,.04,.33}){
     e.panels=new[]{Plate(d,c,1,1,0xffffff,.076,.072,x,y)};
     var z=Observe(c,d,e);
     int n=0;double sx=0,sy=0;
     for(int j=0;j<z.pixels.Length;j++)if(z.pixels[j]>=170){n++;sx+=j%w+.5;sy+=j/w+.5;}
     Require(n>0,"projected target");
     err.Add(Math.Sqrt(Num.Sq(sx/n-(w*.5-x*focal))+Num.Sq(sy/n-(h*.5-y*focal))));
     Trace("targets","left_m,up_m,ideal_col,ideal_row,column,row,error_px",x,y,w*.5-x*focal,h*.5-y*focal,sx/n,sy/n,err.Last());
    }
    double rms=Math.Sqrt(err.Average(v=>v*v));
    Near(rms,0,1,"reprojection");
    e.panels=new[]{Plate(d,c,1,1,0xef4524)};
    var color=Observe(c,d,e);Capture("color",color);
    foreach(int half in new[]{0,5,11,16}) File.WriteAllBytes(Path.Combine(root,"sync-"+half+".line"),Vision.PalSync(half));
    Near(color.colors[0],239,3,"red");Near(color.colors[1],69,3,"green");Near(color.colors[2],36,3,"blue");
    Require(Vision.PalSync(0).Count(v=>v==0)==64&&Vision.PalSync(5).Count(v=>v==0)==737&&Vision.PalSync(11).Count(v=>v==0)==64,"vertical sync");
    Near(Vision.SyncClock(1)[0],27000000*.02,1e-8,"odd field origin");
    var acquisition=new Vision(c,d,e,new Rand(11));
    e.panels=new[]{Plate(d,c,1,1,0x222222)};
    Require(acquisition.Acquire(pose,.02,1,0,false)==null,"first isolated field");
    e.panels=new[]{Plate(d,c,1,1,0xe0e0e0)};
    var paired=acquisition.Acquire(pose,.04,1,0,false);
    Capture("parity",paired);Require(paired.pixels[0]<40&&paired.pixels[w]>210,"paired order");
    foreach(string fault in new[]{"lost_field","unlock"}){
       var s=new Sensor(d,19,c,e);int j=0;
       while(j<12){s.Tick(pose,null,++j);Pal(fault,s,j);}
       int seq=s.current.seq;
       s.Change(fault);while(j<16){s.Tick(pose,null,++j);Pal(fault,s,j);}
       Require(!s.current.valid&&!s.current.fresh&&s.current.seq==seq,"signal loss");
       s.Change("ok");while(j<23){s.Tick(pose,null,++j);Pal(fault,s,j);}
       Require(!s.current.valid,"partial frame after recovery");
       s.Tick(pose,null,24);Pal(fault,s,24);Require(s.current.valid&&s.current.seq==seq+1,"fresh pair");
    }
    Note("RGB+gray+80x60, 12 targets RMS {0:F4}px, 27MHz / 625 / 50 / 25; loss and recovery OK",rms);
   }
   e.panels=new[]{Plate(d,c,.5,1,0x777777)};
   int dim=Observe(c,d,e).pixels[0];c.camera.exposure=.55;
   int dark=Observe(c,d,e).pixels[0];Require(dim>dark,"exposure");
   c.camera.exposure=4;var clipped=Observe(c,d,e);Near(clipped.pixels[0],255,1,"saturation");Require(clipped.quality[0]==1,"sat flag");
   c.camera.exposure=1;e.panels=new Target[0];
   var p=new Post{x=m.origin.x+.62,y=.064,r=.06,h=.2};
   e.field.posts=new[]{p};
   var old=Observe(c,d,e);Capture("post-left",old);
   p.y=-.11;var moved=Observe(c,d,e);Capture("post-right",moved);
   double a=Center(old,150,0),b=Center(moved,150,0);Require(b>a&&b>w*.5&&a<w*.5,"column direction");
   e.panels=new[]{Plate(d,c,.32,.08,0x101010)};
   var blocked=Observe(c,d,e);Capture("occluded",blocked);Require(blocked.pixels.Max()<32,"occlusion");
   Note("cylinder centroid {0} -> {1}, dark {2} < {3}, clipped {4}",a,b,dark,dim,clipped.pixels[0]);
 }

 static void TippedOptics() {
   var c=Flat(); var o=Empty(c);
   var p=new Post{x=1,y=1,r=.04,h=.26};o.field.posts=new[]{p};
   p.Place(0,0);
   Near(o.Cast(new V3(.5,1,.20),new V3(1,0,0),.9).t,.46,1e-7,"upright upper side");
   p.Place(90,0);
   Near(o.Cast(new V3(.5,1,.04),new V3(1,0,0),.9).t,.37,1e-7,"lying bottom");
   Near(o.Cast(new V3(1.5,1,.04),new V3(-1,0,0),.9).t,.37,1e-7,"lying top");
   Near(o.Cast(new V3(1,.5,.04),new V3(0,1,0),.9).t,.46,1e-7,"lying side");
   Require(!o.Cast(new V3(.5,1,.20),new V3(1,0,0),.9).Any,"above fallen cylinder");
   Near(o.Cast(new V3(1.1,1,.5),new V3(0,0,-1),.9).t,.42,1e-7,"overhanging side");
 }
 static int Main(string[] args){
   System.Threading.Thread.CurrentThread.CurrentCulture=System.Globalization.CultureInfo.InvariantCulture;
   foreach(string v in new[]{"CCD_LINE","ANALOG_VIDEO"}){
    mode=v;BeginLog();
    Test("R22-11",MeshOpenings);
    if(v=="ANALOG_VIDEO")Test("PAL-OUT",PalOutput);
    if(args.Contains("--rules")){Test("R22-01",StandardGates);Test("R22-02",RepeatedRoute);Test("R22-03",RouteDraw);Test("R22-04",TimedRoute);Test("R22-05",GateBeams);Test("R22-06",FieldRules);Test("R22-07",RollingEnvelope);Test("R22-08",DriveAxles);Test("R22-09",FrameFinish);Test("R22-10",ExitProbe);EndLog();continue;}
    Test("P1-02",Legacy);
    Test("P1-03 P1-04",RefereeTest);
    Test("M-03",Linkage);
    Test("P3-01 P3-02",Terrain);
    Test("V-01",Clocks);
    Test("R22-01",StandardGates);Test("R22-02",RepeatedRoute);Test("R22-03",RouteDraw);Test("R22-04",TimedRoute);Test("R22-05",GateBeams);Test("R22-06",FieldRules);Test("R22-07",RollingEnvelope);Test("R22-08",DriveAxles);Test("R22-09",FrameFinish);Test("R22-10",ExitProbe);Test("P1-01 ledges",Ledges);Test("M-06 P1-01 S-02 doorway",Doorway); Test("S-01",Magnetic); Test("S-01 DFT",DFT);
    Test("S-09 faults",Faults);
    Test("S-09 V-06 control",Ablation);
    if(args.Contains("--long"))Test("S-08 V-04",Samples);
    Test("P3-03 S-04",Ranging); Test("P3-05 tilted cylinder",TippedOptics);
    Test("P3-04",TofTiming);
    Test("P4-02 drive",FitDrive);
    Test("S-05 extensions",OptionalIMU);
    if(v=="CCD_LINE")Test("V-02 TSL",ShortLine);
    Test("S-04 double returns",ReturnLayers);
    Test("S-07 sensor interfaces",EncoderForms);
    Test("S-02 exposure",Shutter); Test("S-03",Photo);
    Test("S-05",Inertial);
    Test("S-06",Sonar);
    Test("S-07",Encoder); Test(v=="CCD_LINE"?"S-02 V-02":"S-02 V-03",Camera);
    EndLog();
   }
   File.WriteAllText("work/reports/core-tests.json",System.Text.Json.JsonSerializer.Serialize(rows));
   Console.WriteLine("RESULT "+(total-fail)+"/"+total);
   return fail;
 }
}


