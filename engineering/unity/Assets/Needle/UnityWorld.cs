#if UNITY_6000_0_OR_NEWER
using System;
using UnityEngine;
using System.Collections.Generic;
using UObj=UnityEngine.Object;
namespace Needle {
// The engine is the sole integrator of planar rigid body motion and collision impulses.
// Tire, suspension and suction loads are calculated in SI in Drive at every step.
public sealed class UnityWorld:IWorld,IAssemblyReading {
 GameObject group;
 Rigidbody vehicle;
 readonly Rigidbody[] none=new Rigidbody[0];
 Rigidbody[] barrels;
 Touch touch;
 Transform[] tires,pads;
 Transform sprung;
 Mesh[] postVolumes;
 PhysicsMaterial tire,steel,shell;
 Field field;
 BodySpec b;
 PhysicsSpec options;
 Steering linkage;
 public string Name {get{return "Unity "+Application.unityVersion+" / PhysX 3D";}}
 static Vector3 XYZ(double x,double y,double z){return new Vector3((float)x,(float)z,(float)-y);}
 static Quaternion Heading(double yaw){return Quaternion.Euler(0,(float)(yaw*Num.Deg),0);}
 static PhysicsMaterial Surface(string title,double friction,double bounce) {
   return new PhysicsMaterial(title){staticFriction=(float)friction,dynamicFriction=(float)(friction*.82),bounciness=(float)bounce,
     frictionCombine=PhysicsMaterialCombine.Average,bounceCombine=PhysicsMaterialCombine.Minimum};
 }
 static GameObject Child(Transform parent,string name,Vector3 pos){
   var go=new GameObject(name);go.transform.SetParent(parent,false);go.transform.localPosition=pos;return go;
 }
 static Rigidbody Moving(GameObject obj,double mass){
  var rb=obj.AddComponent<Rigidbody>();rb.mass=(float)mass;rb.useGravity=false;
  rb.constraints=RigidbodyConstraints.FreezePositionY|RigidbodyConstraints.FreezeRotationX|RigidbodyConstraints.FreezeRotationZ;
  rb.linearDamping=0;rb.angularDamping=0;rb.maxAngularVelocity=65;
  rb.interpolation=RigidbodyInterpolation.None;rb.sleepThreshold=0;
  rb.solverIterations=14;rb.solverVelocityIterations=9;
  rb.maxDepenetrationVelocity=1.5f;
  return rb;
 }
 GameObject Box(Transform parent,string name,double x,double y,double z,double length,double width,double height){
   var o=Child(parent,name,XYZ(x,y,z));
   var shape=o.AddComponent<BoxCollider>();shape.size=XYZ(length,-width,height);shape.sharedMaterial=tire;
   return o;
 }
 static Mesh Cylinder(double r,double h) {
  // Inscribed 56-segment hull. For R=0.1 m the inscribed radius error stays below 0.16 mm.
  const int N=56;
  var v=new Vector3[N*2+2];var ix=new List<int>();
  for(int i=0;i<N;i++){
   double a=2*Math.PI*i/N;
   v[i]=XYZ(r*Math.Cos(a),r*Math.Sin(a),-h*.5);
   v[i+N]=v[i]+Vector3.up*(float)h;
   int j=(i+1)%N;
   ix.AddRange(new[]{i,j,i+N, i+N,j,j+N, 2*N,j,i, 2*N+1,i+N,j+N});
  }
  v[2*N]=Vector3.down*(float)(h*.5);v[2*N+1]=-v[2*N];
  Mesh m=new Mesh{name="Cylinder hull"};m.vertices=v;m.triangles=ix.ToArray();m.RecalculateBounds();
  return m;
 }
 public void Boot(Field f,Car c,BodySpec body,PhysicsSpec p){
  if(group)Dispose();
  b=body;options=p;field=f;linkage=new Steering(b);
  Physics.simulationMode=SimulationMode.Script;
  Time.fixedDeltaTime=(float)Num.DT;
  Physics.defaultContactOffset=.0003f;Physics.bounceThreshold=.055f;
  tire=Surface("Vehicle",.27,p.bounce);steel=Surface("Frame",.21,p.bounce);
  shell=Surface("Barrel",.32,p.bounce);
  group=new GameObject("NeedleMini | Field");
  foreach(var g in field.gates){
    foreach(var item in g.blocks){
      var postCenter=g.pos+g.axis*item.side;
      var go=Child(group.transform,"Gate "+g.id,XYZ(postCenter.x,postCenter.y,(item.z0+item.z1)*.5));
      go.transform.rotation=Heading(Math.Atan2(g.normal.y,g.normal.x));
      var block=go.AddComponent<BoxCollider>();
      block.size=XYZ(item.depth,-item.wide,item.z1-item.z0);block.sharedMaterial=steel;
    }
  }
  barrels=new Rigidbody[f.posts.Length];postVolumes=new Mesh[barrels.Length];
  for(int i=0;i<barrels.Length;i++){
   var post=f.posts[i];
   var bodyObj=Child(group.transform,"Cylinder "+post.id,XYZ(post.x,post.y,post.h*.5));bodyObj.layer=8;
   var hull=bodyObj.AddComponent<MeshCollider>();hull.convex=true;
   hull.sharedMesh=postVolumes[i]=Cylinder(post.r,post.h);
   hull.sharedMaterial=shell;
   var rb=barrels[i]=Moving(bodyObj,p.postKg);
   rb.centerOfMass=Vector3.zero;
   float side=(float)(p.postKg*(post.h*post.h+3*post.r*post.r)/12);
   rb.inertiaTensorRotation=Quaternion.identity;rb.inertiaTensor=new Vector3(side,(float)(.5*p.postKg*post.r*post.r),side);
   rb.collisionDetectionMode=CollisionDetectionMode.ContinuousSpeculative;
  }
  var chassis=Child(group.transform,b.name,XYZ(c.x,c.y,b.cgz));
  chassis.transform.rotation=Heading(c.yaw);
  double center=.5*(b.xmax+b.xmin)-b.cg;
  sprung=Child(chassis.transform,"Suspended body",Vector3.zero).transform;
  pads=new Transform[b.pads.Length];
  for(int i=0;i<pads.Length;i++){
     var pad=b.pads[i];V2 point=pad.Point(b,c);
     pads[i]=Box(sprung,"CAD "+i,point.x,point.y,pad.z-b.cgz,pad.l,pad.w,pad.h).transform;
  }
  if(pads.Length==0){
  Box(sprung,"Deck",center,-b.cgy,(b.height+b.Deck)*.5-b.cgz,
    b.xmax-b.xmin,Math.Min(.053,b.width*.68),b.height-b.Deck);
  Box(sprung,"Rear tray",-.001-b.cg,-b.cgy,.024-b.cgz,
    Math.Min(.037,b.axle*.45),Math.Min(.078,b.width*.72),.038);
  Box(sprung,"Bridge",b.axle-b.cg,-b.cgy,.039-b.cgz,.012,b.k+.01,.008);
  }
  tires=new Transform[4];
  for(int i=0;i<4;i++){
    V2 q=linkage.WheelCenter(i,c);
    tires[i]=Box(sprung,"Wheel "+i,q.x,q.y,b.r-b.cgz,2*b.r,b.tread,2*b.r).transform;
  }
  vehicle=Moving(chassis,b.mass);
  vehicle.centerOfMass=Vector3.zero;
  vehicle.inertiaTensorRotation=Quaternion.identity;
  vehicle.inertiaTensor=new Vector3((float)b.ix,(float)b.iz,(float)b.iy);
  vehicle.collisionDetectionMode=CollisionDetectionMode.ContinuousDynamic;
  touch=chassis.AddComponent<Touch>();
  Physics.SyncTransforms();
 }
 // Substep only within reach of a potential contact. Cover translation and the
 // swept speed of the steering knuckles. The public sample clock remains 200 Hz.
 int ContactSlices(Car c){
   double extent=Num.Hyp(Math.Max(b.xmax-b.cg,b.cg-b.xmin),b.width*.64+Math.Abs(b.cgy));
   double tip=c.Vel.Len+Math.Abs(c.w)*extent;
   double reach=extent+.038+tip*Num.DT;
   double speed=0;
   bool near=false;
   foreach(var gate in field.gates)foreach(var q in gate.uprights){
     if((q-c.Pos).Len<reach){near=true;speed=tip;}
   }
   for(int i=0;i<field.posts.Length;i++){
     var p=field.posts[i];double pv=Num.Hyp(p.vx,p.vy)+Math.Abs(p.spin)*p.r;
     if((p.Pos-c.Pos).Len<reach+p.r+pv*Num.DT){near=true;speed=Math.Max(speed,tip+pv);}
     if(pv<.05)continue;
     foreach(var gate in field.gates)foreach(var q in gate.uprights)
      if((q-p.Pos).Len<p.r+.038+pv*Num.DT){near=true;speed=Math.Max(speed,pv);}
     for(int j=0;j<field.posts.Length;j++)if(j!=i){
       var other=field.posts[j];double v=pv+Num.Hyp(other.vx,other.vy);
       if((p.Pos-other.Pos).Len<p.r+other.r+.006+v*Num.DT){near=true;speed=Math.Max(speed,v);}
     }
   }
   if(!near)return 1;
   return Math.Min(64,Math.Max(2,(int)Math.Ceiling((speed+.065)*Num.DT/.00040)));
 }
 public void Step(Car c,V2 force,double torque){
   touch.bits=0;
   sprung.localPosition=Vector3.up*(float)c.z;
   sprung.localRotation=Quaternion.AngleAxis((float)(Num.Deg*c.pitch),Vector3.forward)*Quaternion.AngleAxis((float)(Num.Deg*c.roll),Vector3.right);
   for(int i=0;i<pads.Length;i++){
     var p=b.pads[i];if(p.pivot==0)continue;
     V2 q=p.Point(b,c);
     pads[i].localPosition=XYZ(q.x,q.y,p.z-b.cgz);
     pads[i].localRotation=Heading(c.wheels[p.pivot>0?0:1].angle);
   }
   for(int i=0;i<2;i++){
     V2 q=linkage.WheelCenter(i,c);
     tires[i].localPosition=XYZ(q.x,q.y,b.r-b.cgz);
     tires[i].localRotation=Heading(c.wheels[i].angle);
   }
   Physics.SyncTransforms();
   int slices=ContactSlices(c);
   double dt=Num.DT/slices;
   for(int step=0;step<slices;step++){
     for(int i=0;i<barrels.Length;i++){
       var rb=barrels[i];Vector3 v=rb.linearVelocity;
       double value=v.magnitude;
       if(value>0)rb.linearVelocity=v*(float)(Math.Max(0,1-options.postMu*Num.G*dt/value)*Math.Exp(-options.postDamp*dt));
       var av=rb.angularVelocity;
       if(av.y!=0)rb.angularVelocity=new Vector3(0,(float)Num.Move(av.y,0,options.postMu*Num.G*dt*.5/field.posts[i].r),0);
     }
     // Force mode is integrated over the supplied dt. Reapply after each Simulate.
     vehicle.AddForce(XYZ(force.x,force.y,0),ForceMode.Force);
     vehicle.AddTorque(Vector3.up*(float)torque,ForceMode.Force);
     Physics.Simulate((float)dt);
     for(int i=0;i<barrels.Length;i++)field.posts[i].phase+=barrels[i].angularVelocity.y*dt;
   }
   // Read the authoritative solver states only after simulation completes.
   Vector3 pos=vehicle.position,vel=vehicle.linearVelocity,front=vehicle.rotation*Vector3.right;
   c.x=pos.x;c.y=-pos.z;c.yaw=Math.Atan2(-front.z,front.x);c.w=vehicle.angularVelocity.y;
   c.vx=vel.x;c.vy=-vel.z;c.contact=touch.bits;
   for(int i=0;i<barrels.Length;i++){
    var rb=barrels[i];var post=field.posts[i];Vector3 pt=rb.position,speed=rb.linearVelocity;
    post.x=pt.x;post.y=-pt.z;post.vx=speed.x;post.vy=-speed.z;
    post.spin=rb.angularVelocity.y;
   }
 }
 public InstanceReading ReadInstance(){
   // The origin is the point under the rear axle, inferred from its two colliders.
   Vector3 back=.5f*(tires[2].localPosition+tires[3].localPosition);
   back.y-=.5f*tires[2].GetComponent<BoxCollider>().size.y;
   Vector3 cg=vehicle.centerOfMass-back;
   Vector3 i=vehicle.inertiaTensor;
   return new InstanceReading{mass=vehicle.mass,cg=cg.x,cgy=-cg.z,cgz=cg.y,
      ix=i.x,iy=i.z,iz=i.y,wheels=tires.Length,shapes=vehicle.GetComponentsInChildren<Collider>().Length};
 }
 public void Dispose(){
  if(group){group.SetActive(false);UObj.Destroy(group);group=null;}
  if(postVolumes!=null)foreach(var h in postVolumes)if(h)UObj.Destroy(h);
  if(tire)UObj.Destroy(tire);if(steel)UObj.Destroy(steel);if(shell)UObj.Destroy(shell);
  barrels=none;
 }
}
}
#endif
