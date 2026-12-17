using System;
using System.Collections.Generic;
namespace Needle {
// Car frame x forward, y left, z up, right handed. Positive pitch lifts the nose.
public struct Basis {
 public V3 x,y,z;
 public Basis(double yaw,double pitch,double roll) {
  double a=Math.Cos(yaw),b=Math.Sin(yaw),c=Math.Cos(pitch),s=Math.Sin(pitch),u=Math.Cos(roll),v=Math.Sin(roll);
  x=new V3(c*a,c*b,s);
  y=new V3(-b*u-a*s*v,a*u-b*s*v,c*v);
  z=x.Cross(y);
 }
 public V3 Local(V3 p){return new V3(p.Dot(x),p.Dot(y),p.Dot(z));}
 public V3 ToWorld(V3 p){return x*p.x+y*p.y+z*p.z;}
 public Basis Rot(Basis r){return new Basis{x=ToWorld(r.x),y=ToWorld(r.y),z=ToWorld(r.z)};}
}
public struct Mount {
 public V3 origin;
 public Basis axes;
 public Mount(Car c,BodySpec body,Device d,double delta=0) {
  double yaw=c.yaw+c.w*delta,pitch=c.pitch+c.pitchRate*delta,roll=c.roll+c.rollRate*delta;
  Basis car=new Basis(yaw,pitch,roll);
  axes=car.Rot(new Basis(d.yaw*Num.Rad,d.pitch*Num.Rad,d.roll*Num.Rad));
  origin=new V3(c.x+c.vx*delta,c.y+c.vy*delta,c.z+body.cgz+c.vz*delta)+car.ToWorld(new V3(d.x-body.cg,d.y-body.cgy,d.z-body.cgz));
 }
 public V3 Ray(double right,double up){
   return (axes.x+axes.y*(-right)+axes.z*up).Unit;
 }
}
public enum Surface { None,Floor,Mesh,Bump,Gate,Column,Test }
public struct Hit {
 public double t,cos,rho;
 public int color;
 public Surface surface;
 public bool Any {get{return surface!=Surface.None;}}
 public void Set(double depth,double normal,double reflectance,int rgb,Surface kind){
  if(depth<.0005||depth>=t)return;
  t=depth;cos=Math.Abs(normal);rho=reflectance;color=rgb;surface=kind;
 }
}
public struct Target {
 public V3 p,n;
 public V3 side,up;
 public double halfWidth,halfHeight,rho;
 public int color;
 public Target(V3 center,V3 normal,double w,double h,double reflectance,int rgb){
  p=center;n=normal.Unit;side=(Math.Abs(n.z)>.999?new V3(1,0,0):new V3(-n.y,n.x,0).Unit);up=n.Cross(side);
  halfWidth=w*.5;halfHeight=h*.5;rho=reflectance;color=rgb;
 }
 public void Trace(V3 p0,V3 dir,ref Hit h){
   double incidence=n.Dot(dir); if(Math.Abs(incidence)<1e-10)return;
   double distance=n.Dot(p-p0)/incidence;if(distance<=0||distance>=h.t)return;
   V3 q=p0+dir*distance-p;
   if(Math.Abs(side.Dot(q))<=halfWidth&&Math.Abs(up.Dot(q))<=halfHeight)h.Set(distance,incidence,rho,color,Surface.Test);
 }
}
public sealed class Optics {
 public Field field;
 public Target[] panels=new Target[0];
 public bool ground=true;
 // Six settled states span 25 ms. Interpolate the car and every column at the
 // same time, even if impulses have changed velocity since the scan started.
 const int Memory=6;
 public struct ColumnPose {
   public V3 center,axis;
   public double y {get{return center.y;}}
   public ColumnPose(Post p,double dt=0){
     center=new V3(p.x+dt*p.vx,p.y+dt*p.vy,(p.z>0?p.z:p.h*.5)+dt*p.vz);
     axis=new V3(p.ax,p.ay,p.az);
     if(dt!=0)axis=(axis+new V3(p.wx,p.wy,p.spin).Cross(axis)*dt).Unit;
   }
   public ColumnPose Mix(ColumnPose b,double u){
     return new ColumnPose{center=center+(b.center-center)*u,axis=(axis+(b.axis-axis)*u).Unit};
   }
 }
 struct Pose {public V3 p;public double yaw,pitch,roll;public ColumnPose[] posts;}
 readonly Pose[] past=new Pose[Memory];
 int filled,index;
 readonly Exposure instant=new Exposure();
 public Optics(Field f){field=f;}
 public sealed class Exposure {
  public Mount camera;
  public ColumnPose[] posts;
 }
 public void Remember(Car c){
   index=(index+1)%Memory;filled=Math.Min(Memory,filled+1);
   var p=past[index];
   p.p=new V3(c.x,c.y,c.z);p.yaw=c.yaw;p.pitch=c.pitch;p.roll=c.roll;
   if(p.posts==null||p.posts.Length!=field.posts.Length)p.posts=new ColumnPose[field.posts.Length];
   for(int j=0;j<p.posts.Length;j++)p.posts[j]=new ColumnPose(field.posts[j]);
   past[index]=p;
 }
 public void At(Exposure e,Car c,BodySpec b,Device d,double delta){
   int n=field.posts.Length;
   if(e.posts==null||e.posts.Length!=n)e.posts=new ColumnPose[n];
   if(filled==0){
     // Analytical single-pose fixtures may specify an instantaneous velocity.
     e.camera=new Mount(c,b,d,delta);
     for(int i=0;i<n;i++){
       Post p=field.posts[i];e.posts[i]=new ColumnPose(p,delta);
     }
     return;
   }
   double back=Num.Clip(-delta/Num.DT,0,filled-1);
   int k=(int)back;double mix=back-k;
   Pose a=past[(index-k+Memory)%Memory],prev=mix>0?past[(index-k-1+Memory)%Memory]:a;
   V3 center=a.p+(prev.p-a.p)*mix;
   double yaw=a.yaw+Num.Wrap(prev.yaw-a.yaw)*mix;
   Basis basis=new Basis(yaw,a.pitch+(prev.pitch-a.pitch)*mix,a.roll+(prev.roll-a.roll)*mix);
   var m=new Mount();
   m.axes=basis.Rot(new Basis(d.yaw*Num.Rad,d.pitch*Num.Rad,d.roll*Num.Rad));
   m.origin=center+new V3(0,0,b.cgz)+basis.ToWorld(new V3(d.x-b.cg,d.y-b.cgy,d.z-b.cgz));
   e.camera=m;
   for(int i=0;i<n;i++)e.posts[i]=mix==0?a.posts[i]:a.posts[i].Mix(prev.posts[i],mix);
 }
 public Mount Prepare(Car c,BodySpec b,Device d,double delta){
   At(instant,c,b,d,delta);return instant.camera;
 }
 // Finite cylinder in its actual pose. Both caps occlude rays after a fall.
 static void Column(ref Hit h,V3 o,V3 d,ColumnPose pose,double r,double height){
   V3 axis=pose.axis,s=o-pose.center;
   double half=height*.5,sa=s.Dot(axis),da=d.Dot(axis),rr=r*r;
   double dd=d.Dot(d),sd=s.Dot(d),ss=s.Dot(s);
   if(sd>=0&&ss>rr+half*half)return;
   double a=dd-da*da,b=sd-sa*da,c=ss-sa*sa-rr;
   if(a>1e-13){
     double disc=b*b-a*c;
     if(disc>=0){
       double root=Math.Sqrt(disc);
       for(int sign=-1;sign<=1;sign+=2){
         double t=(-b+sign*root)/a;
         if(t>.0005&&t<h.t&&Math.Abs(sa+da*t)<=half)h.Set(t,root/r,.9,0xe8ebef,Surface.Column);
       }
     }
   }
   if(Math.Abs(da)<1e-12)return;
   for(int sign=-1;sign<=1;sign+=2){
     double t=(sign*half-sa)/da;
     if(t>.0005&&t<h.t&&ss+2*sd*t+dd*t*t<=rr+half*half+1e-12)
       h.Set(t,da,.9,0xe8ebef,Surface.Column);
   }
 }
 // Local ray interval against the same boxes instantiated by the contact solver.
 static bool Slab(double q,double d,double radius,ref double near,ref double far,ref double incidence){
   if(Math.Abs(d)<1e-11)return Math.Abs(q)<=radius;
   double mid=-q/d,half=radius/Math.Abs(d);
   if(mid-half>near){near=mid-half;incidence=Math.Abs(d);}
   far=Math.Min(far,mid+half);
   return near<=far;
 }
 static void Frame(ref Hit h,V3 o,V3 d,Gate g){
   double a=o.x-g.pos.x,b=o.y-g.pos.y;
   double x=a*g.normal.x+b*g.normal.y,v=d.x*g.normal.x+d.y*g.normal.y;
   if(Math.Abs(x)>Gate.Run&&x*v>=0)return;
   double start=.0005,end=h.t,cos=1;
   if(!Slab(x,v,Gate.Run,ref start,ref end,ref cos))return;
   double y=a*g.axis.x+b*g.axis.y,u=d.x*g.axis.x+d.y*g.axis.y;
   double limit=g.w*.5+Gate.Side;
   if(!Slab(y,u,limit,ref start,ref end,ref cos))return;
   double first=o.z+start*d.z,last=o.z+end*d.z;
   double low=Math.Min(first,last),high=Math.Max(first,last);
   if(low>g.top+.01781||high<0)return;
   if(low<=Gate.Sill){
     // Intersection with the two ramps and flat crown.
     double hx=Math.Abs(x+start*v);
     double z=hx<=Gate.Flat?Gate.Sill:Gate.Edge+(Gate.Sill-Gate.Edge)*(Gate.Run-hx)/(Gate.Run-Gate.Flat);
     if(first>=0&&first<=z)h.Set(start,cos,.5,Gate.Shoe,Surface.Gate);
     if(d.z<0){
       double t=(Gate.Sill-o.z)/d.z;
       if(t>=start&&t<=end&&Math.Abs(x+t*v)<=Gate.Flat)h.Set(t,d.z,.5,Gate.Shoe,Surface.Gate);
     }
     const double slope=(Gate.Sill-Gate.Edge)/(Gate.Run-Gate.Flat);
     for(int j=-1;j<=1;j+=2){
       double dz=d.z+j*slope*v;
       if(dz>=-1e-12)continue;
       double t=(Gate.Sill+slope*(Gate.Flat-j*x)-o.z)/dz;
       if(t<start||t>end||t>=h.t)continue;
       double l=j*(x+t*v);
       if(l>=Gate.Flat&&l<=Gate.Run)h.Set(t,dz/Math.Sqrt(1+slope*slope),.5,Gate.Shoe,Surface.Gate);
     }
   }
   if(start>=h.t)return;
   double y0=y+u*start,y1=y+u*end;
   double lft=Math.Min(y0,y1),rgt=Math.Max(y0,y1);
   if(lft>-.5*g.w&&rgt<.5*g.w&&high<g.top)return;
   for(int i=0;i<g.blocks.Length;i++){
     var item=g.blocks[i];
     if(low>item.z1||high<item.z0||item.side-item.wide*.5>rgt||item.side+item.wide*.5<lft)continue;
     double lo=0,hi=h.t,n=1;
     if(!Slab(x,v,item.depth*.5,ref lo,ref hi,ref n))continue;
     if(!Slab(y-item.side,u,item.wide*.5,ref lo,ref hi,ref n))continue;
     if(!Slab(o.z-(item.z0+item.z1)*.5,d.z,(item.z1-item.z0)*.5,ref lo,ref hi,ref n))continue;
     h.Set(lo,n,item.color==Gate.PVC?g.reflectance:item.color==Gate.Corner?.67:.5,item.color==Gate.PVC?g.finishColor:item.color,Surface.Gate);
   }
 }
 static void Hill(ref Hit h,V3 o,V3 d,Patch b){
   double dx=b.center.x-o.x,dy=b.center.y-o.y;
   double l=d.x*d.x+d.y*d.y,proj=d.x*dx+d.y*dy;
   if(l<1e-12)return;
   double det=proj*proj-l*(dx*dx+dy*dy-b.r*b.r);
   if(det<0)return;
   double a=Math.Max(0,(proj-Math.Sqrt(det))/l),end=Math.Min(h.t,(proj+Math.Sqrt(det))/l);
   if(a>=end||Math.Min(o.z+a*d.z,o.z+end*d.z)>b.h)return;
   double dt=(end-a)/12;
   for(int i=1;i<=12;i++){
      double t=a+i*dt,lo=t-dt;
      V2 p=new V2(o.x+d.x*t,o.y+d.y*t);
      if(o.z+d.z*t>b.Height(p))continue;
      for(int j=0;j<9;j++){double m=.5*(t+lo); if(o.z+d.z*m<=b.Height(new V2(o.x+d.x*m,o.y+d.y*m)))t=m;else lo=m;}
      V2 u=new V2(o.x+d.x*t-b.center.x,o.y+d.y*t-b.center.y);
      double s=4*b.h*(1-u.Dot(u)/(b.r*b.r))/(b.r*b.r);
      V3 normal=new V3(s*u.x,s*u.y,1).Unit;
      h.Set(t,d.Dot(normal),.24,0x575d66,Surface.Bump);break;
   }
 }
 public Hit Cast(V3 o,V3 dir,double limit){return Cast(o,dir,limit,instant.posts);}
 public Hit Cast(V3 o,V3 dir,double limit,ColumnPose[] columns){
   Hit h=new Hit{t=limit,cos=1,color=0x11161d};
   if(ground&&dir.z<-.00001){
    double t=-o.z/dir.z;
    if(t>.0005&&t<limit){
      double x=o.x+dir.x*t,y=o.y+dir.y*t;
      if(x>=0&&x<=field.map.width&&y>=0&&y<=field.map.height){
        h.Set(t,dir.z,.085,0x20232b,Surface.Floor);
        for(int j=0;j<field.grids.Length;j++){
          var m=field.grids[j];V2 uv=(new V2(x,y)-m.center).Local(m.axis);
          if(Math.Abs(uv.x)>m.length*.5||Math.Abs(uv.y)>m.width*.5)continue;
          // The legacy pitch field stores clear opening width. The 13/64 rib
          // fraction matches the view texture and is an optical approximation.
          double period=m.pitch*(64.0/51.0),half=m.pitch*.5;
          bool hole=Math.Abs(uv.x-Math.Round(uv.x/period)*period)<half
                 && Math.Abs(uv.y-Math.Round(uv.y/period)*period)<half;
          h.surface=Surface.Mesh;h.rho=hole?.045:.28;h.color=hole?0x12161b:0x727c81;break;
        }
      }
    }
   }
   for(int i=0;i<field.posts.Length;i++){
    Post p=field.posts[i];
    Column(ref h,o,dir,columns==null||i>=columns.Length?new ColumnPose(p):columns[i],p.r,p.h);
   }
   for(int i=0;i<field.gates.Length;i++)Frame(ref h,o,dir,field.gates[i]);
   if(ground)for(int i=0;i<field.bumps.Length;i++)Hill(ref h,o,dir,field.bumps[i]);
   for(int i=0;i<panels.Length;i++)panels[i].Trace(o,dir,ref h);
   return h;
 }
}
}
