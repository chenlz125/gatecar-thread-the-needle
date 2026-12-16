using System;
using System.Collections.Generic;
using Godot;
using PS = Godot.PhysicsServer3D;
using Param = Godot.PhysicsServer3D.BodyParameter;
using State = Godot.PhysicsServer3D.BodyState;

namespace Needle;

// The Jolt server is authoritative for transforms, velocities, joint-axis constraints,
// angular inertia and impulses. Heights, loads and tyre forces are sampled by Drive in SI.
internal sealed class GodotWorld : IWorld, IAssemblyReading {
    // Smallest contact features are sub-mm. Scaling all lengths, velocities and forces
    // together puts the tabletop car in a stable range for the single-precision solver.
    const float Scale = 20.0f;
    const float Sq = Scale * Scale;
    const double Dt = 1.0 / PhysicsClock.PhysicsHz;
    readonly PhysicsClock clock;
    public string Name { get; }
    readonly List<Rid> bodies = new();
    readonly List<Shape3D> shapes = new();
    readonly List<Transform3D> neutral = new();
    readonly HashSet<Rid> cylinderIds = new();
    Rid space, vehicle;
    Rid[] barrels;
    Field field;
    BodySpec body;
    PhysicsSpec physics;
    Steering linkage;
    InstanceReading readback;
    int wheelBase;
    bool initialized;
    Car car;
    V2 force;
    double torque;
    int contact;
    double oldZ = double.NaN, oldPitch, oldRoll, oldAngle;

    internal GodotWorld(PhysicsClock driver, string engine) { clock = driver; Name = engine; }
    static Vector3 Map(double x, double y, double z) => new((float)(x*Scale), (float)(z*Scale), (float)(-y*Scale));
    static Godot.Basis Heading(double radians) => new(Vector3.Up, (float)radians);
    static Transform3D Pose(double x,double y,double z,double yaw=0) => new(Heading(yaw), Map(x,y,z));
    static void ParamF(Rid rid, Param key, double value) => PS.BodySetParam(rid, key, (float)value);
    Rid Make(Transform3D location,double friction, bool fixedBody=false) {
        Rid rid=PS.BodyCreate();
        bodies.Add(rid);
        PS.BodySetMode(rid, fixedBody ? PS.BodyMode.Static : PS.BodyMode.Rigid);
        PS.BodySetState(rid, State.Transform, location);
        ParamF(rid, Param.Friction, friction);
        ParamF(rid, Param.Bounce, physics.bounce * .5);
        return rid;
    }
    void Movable(Rid id, double mass, Vector3 inertia, bool planar=true) {
        ParamF(id, Param.Mass, mass);
        ParamF(id, Param.GravityScale, 0);
        // A private space has its own default area. Do not add the area's drag to
        // the calibrated rolling resistance or to the post's Coulomb friction.
        PS.BodySetParam(id, Param.LinearDampMode, (int)PS.BodyDampMode.Replace);
        PS.BodySetParam(id, Param.AngularDampMode, (int)PS.BodyDampMode.Replace);
        ParamF(id, Param.LinearDamp, 0);
        ParamF(id, Param.AngularDamp, 0);
        PS.BodySetParam(id, Param.CenterOfMass, Vector3.Zero);
        PS.BodySetParam(id, Param.Inertia, inertia * Sq);
        if(planar) {
            PS.BodySetAxisLock(id, PS.BodyAxis.LinearY, true);
            PS.BodySetAxisLock(id, PS.BodyAxis.AngularX, true);
            PS.BodySetAxisLock(id, PS.BodyAxis.AngularZ, true);
        } else {
            PS.BodySetCollisionLayer(id,3u);
            PS.BodySetCollisionMask(id,5u);
        }
        PS.BodySetState(id, State.CanSleep, false);
        PS.BodySetEnableContinuousCollisionDetection(id,true);
        PS.BodySetSpace(id,space);
    }
    void Attach(Rid rid, Shape3D shape,Transform3D location) {
        shapes.Add(shape);
        PS.BodyAddShape(rid,shape.GetRid(),location);
        if (rid==vehicle) neutral.Add(location);
    }
    void Box(Rid rid,double x,double y,double z,double length,double width,double height) {
        var box = new BoxShape3D { Size=Map(length,-width,height), Margin=.0005f };
        Attach(rid,box,Pose(x,y,z));
    }
    public void Boot(Field f,Car c,BodySpec spec,PhysicsSpec p) {
        body=spec; field=f; physics=p; linkage=new Steering(body); car=c;
        clock.Dispatch(Create);
    }
    void Create() {
        if (initialized) throw new InvalidOperationException("Space is already in use");
        initialized=true;
        space=PS.SpaceCreate();
        PS.SpaceSetActive(space,false);
        foreach(var g in field.gates) {
            var rid=Make(Pose(g.pos.x,g.pos.y,0,Math.Atan2(g.normal.y,g.normal.x)),.21,true);
            foreach(var q in g.blocks)
                Box(rid,0,q.side,(q.z0+q.z1)*.5,q.depth,q.wide,q.z1-q.z0);
            PS.BodySetSpace(rid,space);
        }
        barrels=new Rid[field.posts.Length];
        if(barrels.Length>0) {
            // Only the free cylinders collide with this floor. The chassis keeps its
            // measured suspension, tyre model, grid leakage and terrain support.
            var floor=Make(Pose(0,0,-.05),physics.postMu,true);
            Box(floor,0,0,0,256,256,.1);
            PS.BodySetCollisionLayer(floor,4u);
            PS.BodySetCollisionMask(floor,2u);
            PS.BodySetSpace(floor,space);
        }
        for(int i=0;i<barrels.Length;i++) {
            var p=field.posts[i];
            var rot=new Quaternion((float)p.qx,(float)p.qy,(float)p.qz,(float)p.qw).Normalized();
            var rid=barrels[i]=Make(new Transform3D(new Godot.Basis(rot),Map(p.x,p.y,p.z)),physics.postMu);
            cylinderIds.Add(rid);
            var hull=new CylinderShape3D { Radius=(float)(Scale*p.r), Height=(float)(Scale*p.h), Margin=.0005f };
            Attach(rid,hull,Transform3D.Identity);
            float side=(float)(physics.postKg*(p.h*p.h+3*p.r*p.r)/12);
            Movable(rid,physics.postKg,new Vector3(side,(float)(.5*physics.postKg*p.r*p.r),side),false);
        }
        var b=body;
        vehicle=Make(Pose(car.x,car.y,b.cgz,car.yaw),.27);
        foreach(var pad in b.pads) {
            V2 pos=pad.Point(b,car);
            Box(vehicle,pos.x,pos.y,pad.z-b.cgz,pad.l,pad.w,pad.h);
        }
        if(b.pads.Length==0){
            Box(vehicle,.5*(b.xmax+b.xmin)-b.cg,-b.cgy,(b.height+b.Deck)*.5-b.cgz,
              b.xmax-b.xmin,Math.Min(.053,b.width*.68),b.height-b.Deck);
            Box(vehicle,-.001-b.cg,-b.cgy,.024-b.cgz,Math.Min(.037,b.axle*.45),Math.Min(.078,b.width*.72),.038);
            Box(vehicle,b.axle-b.cg,-b.cgy,.039-b.cgz,.012,b.k+.01,.008);
        }
        wheelBase=neutral.Count;
        for(int i=0;i<4;i++) {
            V2 q=linkage.WheelCenter(i,car);
            Box(vehicle,q.x,q.y,b.r-b.cgz,2*b.r,b.tread,2*b.r);
        }
        PS.BodySetMaxContactsReported(vehicle,32);
        Movable(vehicle,b.mass,new Vector3((float)b.ix,(float)b.iz,(float)b.iy));
        var a=PS.BodyGetShapeTransform(vehicle,wheelBase+2).Origin;
        var d=PS.BodyGetShapeTransform(vehicle,wheelBase+3).Origin;
        var cg=(PS.BodyGetParam(vehicle,Param.CenterOfMass).AsVector3()-(a+d)*.5f)/Scale;
        var moment=PS.BodyGetParam(vehicle,Param.Inertia).AsVector3()/Sq;
        readback=new InstanceReading{
            mass=PS.BodyGetParam(vehicle,Param.Mass).AsDouble(),
            cg=cg.X, cgy=-cg.Z, cgz=cg.Y+b.r, ix=moment.X,iy=moment.Z,iz=moment.Y,
            shapes=PS.BodyGetShapeCount(vehicle), wheels=PS.BodyGetShapeCount(vehicle)-wheelBase
        };
    }
    public InstanceReading ReadInstance() => readback;
    void Align() {
        // Suspension is visual and geometric. Keep Jolt's center of mass on its locked plane.
        bool changed = Math.Abs(car.z-oldZ)>1e-7 || double.IsNaN(oldZ)
           || Math.Abs(car.pitch-oldPitch)>1e-6 || Math.Abs(car.roll-oldRoll)>1e-6;
        if(!changed && Math.Abs(car.servo-oldAngle)<1e-6) return;
        oldZ=car.z; oldPitch=car.pitch; oldRoll=car.roll; oldAngle=car.servo;
        var tilt=new Godot.Basis(Vector3.Back,(float)car.pitch)*new Godot.Basis(Vector3.Right,(float)car.roll);
        var offset=new Transform3D(tilt,Map(0,0,car.z));
        for(int i=0;i<neutral.Count;i++) {
            Transform3D t=neutral[i];
            if(i>=wheelBase && i<wheelBase+2){
                int index=i-wheelBase;
                var p=linkage.WheelCenter(index,car);
                t=Pose(p.x,p.y,body.r-body.cgz,car.wheels[index].angle);
            }else if(i<body.pads.Length && body.pads[i].pivot!=0){
                var pad=body.pads[i];
                V2 q=pad.Point(body,car);
                t=Pose(q.x,q.y,pad.z-body.cgz,car.wheels[pad.pivot>0?0:1].angle);
            }else if(!changed) continue;
            PS.BodySetShapeTransform(vehicle,i,offset*t);
        }
    }
    public void Step(Car c,V2 traction,double yawTorque) {
        car=c; force=traction; torque=yawTorque; contact=0;
        clock.Dispatch(Begin, Apply, Observe, End);
    }
    void Begin() {
        Align();
        PS.SpaceSetActive(space,true);
    }
    void Apply() {
        for(int i=0;i<barrels.Length;i++){
            var id=barrels[i]; var p=field.posts[i];
            // The solver resolves impact moments, sliding friction and lifting at
            // the rim. Gravity is explicit because the chassis space has zero gravity.
            var pose=PS.BodyGetState(id,State.Transform).AsTransform3D();
            var axis=pose.Basis.Y;
            double cos=Math.Clamp(Math.Abs(axis.Y),0,1),sin=Math.Sqrt(1-cos*cos);
            double gap=pose.Origin.Y/Scale-(p.h*.5*cos+p.r*sin);
            var impulse=Vector3.Down*(float)(physics.postKg*Num.G*Scale*Dt);
            if(gap<.0007) {
                var v=PS.BodyGetState(id,State.LinearVelocity).AsVector3();
                impulse-=new Vector3(v.X,0,v.Z)*(float)(physics.postKg*physics.postDamp*Dt);
                if(cos<.12 && physics.postRoll>0) {
                    var w=PS.BodyGetState(id,State.AngularVelocity).AsVector3();
                    double spin=w.Dot(axis);
                    double moment=physics.postKg*p.r*Sq*Math.Min(physics.postRoll*Num.G*Dt,.5*p.r*Math.Abs(spin));
                    PS.BodyApplyTorqueImpulse(id,axis*(float)(-Math.Sign(spin)*moment));
                }
            }
            PS.BodyApplyCentralImpulse(id,impulse);
        }
        PS.BodyApplyCentralImpulse(vehicle,Map(force.x*Dt,force.y*Dt,0));
        PS.BodyApplyTorqueImpulse(vehicle,Vector3.Up*(float)(torque*Dt*Sq));
    }
    void Observe() {
        var state=PS.BodyGetDirectState(vehicle);
        if(state==null) throw new InvalidOperationException("Jolt did not return a vehicle body");
        int count=state.GetContactCount();
        for(int i=0;i<count;i++) contact |= cylinderIds.Contains(state.GetContactCollider(i)) ? 2 : 1;
        for(int i=0;i<barrels.Length;i++) {
            var p=field.posts[i];var id=barrels[i];
            var t=PS.BodyGetState(id,State.Transform).AsTransform3D();
            p.phase+=PS.BodyGetState(id,State.AngularVelocity).AsVector3().Dot(t.Basis.Y)*Dt;
            p.tilt=Math.Acos(Math.Clamp((double)t.Basis.Y.Y,-1,1))*Num.Deg;
            p.peakTilt=Math.Max(p.peakTilt,p.tilt);
        }
    }
    void End() {
        PS.SpaceSetActive(space,false);
        Transform3D t=PS.BodyGetState(vehicle,State.Transform).AsTransform3D();
        var velocity=PS.BodyGetState(vehicle,State.LinearVelocity).AsVector3();
        car.x=t.Origin.X/Scale;car.y=-t.Origin.Z/Scale;
        car.yaw=Math.Atan2(-t.Basis.X.Z,t.Basis.X.X);
        car.vx=velocity.X/Scale;car.vy=-velocity.Z/Scale;
        car.w=PS.BodyGetState(vehicle,State.AngularVelocity).AsVector3().Y;
        car.contact=contact;
        for(int i=0;i<barrels.Length;i++) {
            var p=field.posts[i];var id=barrels[i];
            var pose=PS.BodyGetState(id,State.Transform).AsTransform3D();
            var pt=pose.Origin;var q=pose.Basis.GetRotationQuaternion().Normalized();
            p.qx=q.X;p.qy=q.Y;p.qz=q.Z;p.qw=q.W;
            p.ax=pose.Basis.Y.X;p.ay=-pose.Basis.Y.Z;p.az=pose.Basis.Y.Y;
            var v=PS.BodyGetState(id,State.LinearVelocity).AsVector3();
            p.x=pt.X/Scale;p.y=-pt.Z/Scale;p.vx=v.X/Scale;p.vy=-v.Z/Scale;
            var w=PS.BodyGetState(id,State.AngularVelocity).AsVector3();
            p.z=pt.Y/Scale;p.vz=v.Y/Scale;p.wx=w.X;p.wy=-w.Z;p.spin=w.Y;
        }
    }
    public void Dispose(){
        if(!initialized)return;
        clock.Dispatch(()=>{
            PS.SpaceSetActive(space,false);
            foreach(var id in bodies)PS.FreeRid(id);
            foreach(var shape in shapes)shape.Dispose();
            bodies.Clear();shapes.Clear();neutral.Clear();cylinderIds.Clear();
            PS.FreeRid(space);initialized=false;
        });
    }
}
