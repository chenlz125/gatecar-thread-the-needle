using System;
using System.Linq;
using System.Collections.Generic;
namespace Needle {
public sealed class Steering {
 readonly BodySpec b;
 readonly double[] lut;
 public Steering(BodySpec car) {
  b=car;int n=(int)Math.Ceiling(car.limit*10);
  lut=new double[n+1];
  for(int i=1;i<=n;i++)lut[i]=Solve(i*.1*Num.Rad);
 }
 public double Ideal(double a){return Math.Atan2(b.axle*Math.Sin(a),b.axle*Math.Cos(a)+b.k*Math.Sin(a));}
 public V2 Joint(int side,double a) {
  return new V2(b.axle,side*b.k*.5)+new V2(-b.arm,-side*b.toe).Rot(a);
 }
 public double Solve(double a){
   if(a<=0)return 0;
   double lo=0,hi=a;
   V2 q=Joint(1,a);
   for(int i=0;i<42;i++){
    double t=(lo+hi)*.5;
    if((q-Joint(-1,t)).Len>b.k-2*b.toe)hi=t;else lo=t;
   }
   Num.Require(Math.Abs((q-Joint(-1,hi)).Len-(b.k-2*b.toe))<1e-6,"Steering linkage cannot close");
   return hi;
 }
 public double Outer(double a){
  double i=Num.Clip(a*Num.Deg*10,0,lut.Length-1);
  int j=Math.Min(lut.Length-2,(int)i);return lut[j]+(i-j)*(lut[j+1]-lut[j]);
 }
 public void Apply(Car c){
   double a=c.servo,o=Outer(Math.Abs(a));
   c.wheels[0].angle=a>=0?a:-o;
   c.wheels[1].angle=a<=0?a:o;
 }
 public V2 WheelCenter(int i,Car c){
   int s=i%2==0?1:-1;
   return new V2((i<2?b.axle:0)-b.cg,(i<2?b.k:b.track)*s*.5-b.cgy)+(i<2?new V2(0,s*(b.track-b.k)*.5).Rot(c.wheels[i].angle):new V2());
 }
}
public interface IWorld:IDisposable {
 string Name {get;}
 void Boot(Field f,Car car,BodySpec spec,PhysicsSpec p);
 void Step(Car car,V2 force,double torque);
}
public sealed class Drive {
 readonly BodySpec b;
 readonly PhysicsSpec p;
 public readonly Car car=new Car();
 public readonly Steering linkage;
 readonly Field field;
 readonly IWorld world;
 readonly double[] heights=new double[4];
 readonly double[] wheelTorque=new double[4];
 double prevVZ=0,lpAx=0,lpAy=0;
 public Drive(Config cfg,Field f,IWorld engine){
  b=cfg.car;p=cfg.physics;linkage=new Steering(b);field=f;world=engine;
  car.x=f.start.x;car.y=f.start.y;car.yaw=f.start.angle*Num.Rad;
  Terrain(true);world.Boot(field,car,b,p);
 }
 V2 Global(double x,double y){return car.Pos+new V2(x-b.cg,y-b.cgy).Global(car.F);}
 public void Terrain(bool init=false) {
   var c=car;
   for(int i=0;i<4;i++){
    V2 pt=c.Pos+linkage.WheelCenter(i,c).Global(c.F);
    heights[i]=field.Height(pt);
    c.wheels[i].grid=field.Grid(pt);
   }
   double front=.5*(heights[0]+heights[1]),back=.5*(heights[2]+heights[3]);
   double up=back+(front-back)*b.cg/b.axle;
   double pitch=Math.Atan2(front-back,b.axle),roll=Math.Atan2((heights[0]-heights[1]+heights[2]-heights[3])*.5,b.track);
   double oldZ=c.z,oldP=c.pitch,oldR=c.roll;
   c.z=init?up:Num.Smooth(c.z,up,.013);
   c.roll=init?roll:Num.Smooth(c.roll,roll,.014);
   c.pitch=init?pitch:Num.Smooth(c.pitch,pitch,.014);
   c.pitchRate=init?0:(c.pitch-oldP)/Num.DT;
   c.rollRate=init?0:(c.roll-oldR)/Num.DT;

   V2 intake=Global(.04,0);
   double pitchSin=Math.Sin(c.pitch),rollSin=Math.Sin(c.roll);
   c.gap=b.clearance+c.z+(.04-b.cg)*pitchSin-b.cgy*rollSin-field.Height(intake);
   c.floorGap=b.Deck+c.z;
   if(field.bumps.Length>0||field.NearRamp(c.Pos,b)){
    // Intake lip and underside, including the lower faces of the six retaining nuts.
    for(int j=0;j<16;j++){
      double x=.04+.0131*Math.Cos(j*Math.PI/8),y=.0131*Math.Sin(j*Math.PI/8);
      c.gap=Math.Min(c.gap,b.clearance+c.z+(x-b.cg)*pitchSin+(y-b.cgy)*rollSin-field.Height(Global(x,y)));
    }
    for(int j=0;j<=16;j++)for(int s=-4;s<=4;s++){
      double x=b.xmin+(b.xmax-b.xmin-.006)*j/16,y=s*(x<.018?.009:.0065);
      c.floorGap=Math.Min(c.floorGap,b.Deck+c.z+(x-b.cg)*pitchSin+(y-b.cgy)*rollSin-field.Height(Global(x,y)));
    }
   }
   if(b.revision!="import"){
    // The six lower fasteners stay on the fixed deck even on a flat map.
    for(int j=0;j<6;j++){
     double x=j<2?-.013:j<4?.015:.102,y=(j%2==0?-1:1)*(j<4?.031:.021);
     c.floorGap=Math.Min(c.floorGap,b.Deck-.0014+c.z+(x-b.cg)*pitchSin+(y-b.cgy)*rollSin-field.Height(Global(x,y)));
    }
   }
   double shoe=Support.Height(field,b,c,linkage);
   if(shoe>0){c.floorGap=Math.Min(c.floorGap,-shoe);c.contact|=1;}
   c.skid=Math.Max(0,-Math.Min(c.gap,c.floorGap));
   if(c.skid>0){c.z+=c.skid;c.gap+=c.skid;c.floorGap+=c.skid;}
   c.vz=init?0:(c.z-oldZ)/Num.DT;
   c.az=(c.vz-prevVZ)/Num.DT;prevVZ=c.vz;
   c.mesh=field.Coverage(intake,c.F);
   // A sample at t reports the grip and downforce at t. Tire forces below
   // integrate that state over [t,t+dt). Logged Fx and Fy are that last impulse/dt.
   // fanN is the static force at a 9 mm reference gap on the default assembly.
   double refGap=b.revision=="C"?.009:b.clearance;
   double gapLoss=Math.Min(1.2,Math.Exp((refGap-c.gap)*130));
   c.suction=p.fanN*c.fan*c.fan*(1-p.meshLeak*c.mesh)*gapLoss;
   double normal=b.mass*Num.G*Math.Cos(c.pitch)*Math.Cos(c.roll)+c.suction;
   double frontLoad=Num.Clip((b.mass*Num.G*b.cg+c.suction*.04-b.mass*lpAx*b.cgz)/b.axle,normal*.06,normal*.94);
   double left=Num.Clip(.5+b.cgy/b.track-b.mass*lpAy*b.cgz/(b.track*normal),.08,.92);
   for(int i=0;i<4;i++){
    var wheel=c.wheels[i];
    wheel.load=(i<2?frontLoad:normal-frontLoad)*(i%2==0?left:1-left);
    wheel.grip=p.mu*(wheel.grid?p.meshMu:1);
   }
 }
 public void Step(Input u){
   Car c=car;
   double want=Num.Clip(u.steer,-b.limit,b.limit);
   if(Math.Abs(want)<p.deadDeg)want=0;
   want=Num.Clip(p.zeroDeg+want*(want<0?p.rightGain:p.leftGain),-b.limit,b.limit);
   double rollingRadius=p.rollRadius>0?p.rollRadius:b.r;
   c.servo=Num.Move(c.servo,Num.Smooth(c.servo,want*Num.Rad,p.servoTau),p.servoRate*Num.Rad*Num.DT);
   linkage.Apply(c);
   V2 f=c.F,v=c.Vel.Local(f);

   double target=Num.Clip(u.speed,-p.vmax,p.vmax);
   double curvature=Math.Tan(c.servo)/(b.axle+b.k*.5*Math.Abs(Math.Tan(c.servo)));
   // High suction stiffens the lateral tyre response. Bound the damping rate
   // from the contact Jacobians (translation plus yaw) and integrate the
   // slip within this sample. Jolt still owns the final pose and all contacts.
   const double minSpeed=.28, wheelMass=.023, slipGain=4.2, yawDrag=.00055;
   Span<V2> hubs=stackalloc V2[4], axes=stackalloc V2[4];
   double rate=yawDrag/b.iz;
   for(int i=0;i<4;i++){
    var wheel=c.wheels[i];
    V2 q=hubs[i]=linkage.WheelCenter(i,c), fw=axes[i]=V2.Dir(wheel.angle);
    double longitudinal=1/b.mass+Num.Sq(q.Cross(fw))/b.iz;
    double lateral=1/b.mass+Num.Sq(q.Dot(fw))/b.iz;
    rate+=wheel.load*(p.corner/minSpeed*lateral+23*p.rolling*longitudinal);
    if(i>=2||p.driveAxle=="all")rate+=slipGain*(longitudinal+1/wheelMass);
    wheel.fx=wheel.fy=0;
   }
   int steps=(int)Num.Clip(Math.Ceiling(rate*Num.DT),1,128);
   double dt=Num.DT/steps, motorBlend=1-Math.Exp(-dt/.012), coastBlend=1-Math.Exp(-dt/.008);
   V2 slope=new V2(-Math.Sin(c.pitch)*b.mass*Num.G,-Math.Sin(c.roll)*b.mass*Num.G);
   V2 sum=new V2();
   double omega=c.w,yawTorque=0;
   for(int j=0;j<steps;j++){
    V2 net=slope;
    double moment=-omega*yawDrag;
    if(c.skid>0)net+=v.Unit*(-Math.Min(b.mass*v.Len/dt,320*c.skid));
    for(int i=0;i<4;i++){
     var wheel=c.wheels[i];
     V2 q=hubs[i],fw=axes[i];
     V2 wvel=(v+q.P*omega).Local(fw);
     double maxF=wheel.load*wheel.grip;
     double alpha=Math.Atan2(wvel.y,Math.Max(minSpeed,Math.Abs(wvel.x)));
     double fy=-wheel.load*p.corner*alpha;
     double fx=0,drive=0,slip=0;
     bool powered=i>=2||p.driveAxle=="all";
     if(powered){
       double demand=target*((1-curvature*(q.y+b.cgy))*fw.x+curvature*(q.x+b.cg)*fw.y);
       double torqueCap=p.torque*(Math.Sign(demand)*wheel.v>0?Math.Max(.12,1-.72*Math.Abs(wheel.v)/p.vmax):1);
       double tau=Num.Clip((demand-wheel.v)*b.mass*.57*rollingRadius/p.motorTau,-torqueCap,torqueCap);
       wheelTorque[i]+=(tau-wheelTorque[i])*motorBlend;
       drive=wheelTorque[i]/rollingRadius;
       slip=wheel.v-wvel.x;
       fx=slip*slipGain;
     }else wheel.v+=(wvel.x-wheel.v)*coastBlend;
     fx-=p.rolling*wheel.load*Math.Tanh(wvel.x*23);
     double norm=Num.Hyp(fx,fy),k=norm>maxF?maxF/norm:1;
     wheel.fx+=fx*k/steps;wheel.fy+=fy*k/steps;
     if(powered){
       double tireForce=slip*slipGain*k;
       wheel.v=Num.Clip(wheel.v+(drive-tireForce-wheel.v*.004)*dt/wheelMass,-p.vmax*1.6,p.vmax*1.6);
     }
     wheel.slip=(wheel.v-wvel.x)/Math.Max(.12,Math.Max(Math.Abs(wvel.x),Math.Abs(wheel.v)));
     wheel.spin=wheel.v/rollingRadius;
     wheel.theta+=dt*wheel.spin;
     V2 force=new V2(fx*k,fy*k).Global(fw);
     net+=force;moment+=q.Cross(force);
    }
    v+=net*(dt/b.mass);omega+=moment*dt/b.iz;
    sum+=net*(1.0/steps);yawTorque+=moment/steps;
   }
   V2 last=c.Vel,prev=c.Pos;
   world.Step(c,sum.Global(f),yawTorque);
   V2 dv=(c.Vel-last).Local(c.F)*(1/Num.DT);
   c.ax=dv.x;c.ay=dv.y;lpAx=Num.Smooth(lpAx,Num.Clip(c.ax,-12,12),.04);lpAy=Num.Smooth(lpAy,Num.Clip(c.ay,-12,12),.04);
   c.dist+=(c.Pos-prev).Len;
   c.fan=Num.Smooth(c.fan,Num.Clip(u.fan,0,1),p.fanTau);
   c.speed=c.Vel.Dot(c.F);Terrain();
   if(double.IsNaN(c.x+c.y+c.speed+c.w)||Math.Abs(c.w)>100||c.Vel.Len>12)throw new InvalidOperationException("Unstable vehicle state");
 }
}
}
