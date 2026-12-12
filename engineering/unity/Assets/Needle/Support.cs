// The planar PhysX chassis cannot move vertically under a normal impulse.
// Height/roll/pitch come from the wheels. Resolve shallow upward-facing
// contacts with the ledges of a shoe here, after the wheel pose changes.
// Deep contacts and side impacts still belong to the rigid-body solver.
using System;
namespace Needle {
public static class Support {
 static readonly V3 X=new V3(1,0,0),Y=new V3(0,1,0),Z=new V3(0,0,1);
 struct Test {
   public V3 d,a,b,c,r;
   public double lift,normalZ;
   // A box pair ceases to overlap along a separating axis n when
   // abs(n.d + h*n.z) reaches the sum of the two projected radii.
   public bool Axis(V3 n) {
     double sq=n.Dot(n);if(sq<1e-16)return true;
     double x=d.Dot(n),len=Math.Abs(n.Dot(a))+Math.Abs(n.Dot(b))+Math.Abs(n.Dot(c))
       +Math.Abs(n.x)*r.x+Math.Abs(n.y)*r.y+Math.Abs(n.z)*r.z;
     if(Math.Abs(x)>=len)return false;
     if(Math.Abs(n.z)>1e-11) {
       double h=(len-Math.Sign(n.z)*x)/Math.Abs(n.z);
       if(h<lift){lift=h;normalZ=Math.Abs(n.z)/Math.Sqrt(sq);}
     }
     return true;
   }
   public bool Check(V3 t){return Axis(t)&&Axis(t.Cross(X))&&Axis(t.Cross(Y))&&Axis(t.Cross(Z));}
   public double Top(V3 center,GateBlock block) {
     if(center.z<block.z1)return 0;
     d=center-new V3(0,block.side,.5*(block.z0+block.z1));r=new V3(block.depth*.5,block.wide*.5,(block.z1-block.z0)*.5);
     lift=double.MaxValue;normalZ=0;
     if(!(Axis(Z)&&Axis(X)&&Axis(Y)&&Check(a)&&Check(b)&&Check(c)))return 0;
     // A near-vertical wall must never be used as a ramp into the upright.
     return normalZ>.8&&lift<=.002?lift:0;
   }
 }
 static double Part(Gate gate,Basis tilt,V3 origin,V2 p,double z,double angle,double length,double width,double height){
   double co=Math.Cos(angle),si=Math.Sin(angle);
   V3 center=origin+tilt.ToWorld(new V3(p.x,p.y,z));
   Test t=new Test{a=(tilt.x*co+tilt.y*si)*(.5*length),b=(tilt.y*co-tilt.x*si)*(.5*width),c=tilt.z*(height*.5)};
   double lift=0;
   foreach(var block in gate.blocks)if(block.color==Gate.Shoe)
      lift=Math.Max(lift,t.Top(center,block));
   return lift;
 }
 public static double Height(Field field,BodySpec b,Car car,Steering link){
   double value=0;
   double length=Num.Hyp(Math.Max(b.xmax-b.cg,b.cg-b.xmin),b.width*.6+Math.Abs(b.cgy))+.045;
   foreach(Gate g in field.gates) {
     V2 q=(car.Pos-g.pos).Local(g.normal);
     if(Math.Abs(q.x)>length||Math.Abs(Math.Abs(q.y)-(g.w*.5+Gate.Half))>length)continue;
     V3 origin=new V3(q.x,q.y,b.cgz+car.z);
     Basis tilt=new Basis(car.yaw-Math.Atan2(g.normal.y,g.normal.x),car.pitch,car.roll);
     foreach(Pad p in b.pads){
       double ang=p.pivot==0?0:car.wheels[p.pivot>0?0:1].angle;
       value=Math.Max(value,Part(g,tilt,origin,p.Point(b,car),p.z-b.cgz,ang,p.l,p.w,p.h));
     }
     if(b.pads.Length==0) {
       value=Math.Max(value,Part(g,tilt,origin,new V2(.5*(b.xmin+b.xmax)-b.cg,-b.cgy),.5*(b.height+b.Deck)-b.cgz,0,b.xmax-b.xmin,Math.Min(.053,b.width*.68),b.height-b.Deck));
       value=Math.Max(value,Part(g,tilt,origin,new V2(-.001-b.cg,-b.cgy),.024-b.cgz,0,Math.Min(.037,b.axle*.45),Math.Min(.078,b.width*.72),.038));
       value=Math.Max(value,Part(g,tilt,origin,new V2(b.axle-b.cg,-b.cgy),.039-b.cgz,0,.012,b.k+.01,.008));
     }
     for(int i=0;i<4;i++)value=Math.Max(value,Part(g,tilt,origin,link.WheelCenter(i,car),b.r-b.cgz,car.wheels[i].angle,b.r*2,b.tread,b.r*2));
   }
   return value;
 }
}
}
