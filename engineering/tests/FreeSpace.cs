using Needle;
// Independent force-balance fixture for fast, collision-free unit tests. Not included in Unity.
sealed class FreeSpace:IWorld {
 BodySpec b;
 public string Name{get{return "free space test fixture";}}
 public void Boot(Field f,Car c,BodySpec spec,PhysicsSpec p){b=spec;}
 public void Step(Car c,V2 force,double torque){
   c.vx+=force.x/b.mass*Num.DT;c.vy+=force.y/b.mass*Num.DT;
   c.w+=torque/b.iz*Num.DT;
   c.yaw=Num.Wrap(c.yaw+Num.DT*c.w);c.x+=c.vx*Num.DT;c.y+=c.vy*Num.DT;
 }
 public void Dispose(){}
}
