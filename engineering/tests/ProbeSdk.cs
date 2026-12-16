using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using Needle;
class ProbeSdk{
 static void Main(){
  var root="work/plugin/";
  using(var w=new StreamWriter("work/reports/controllers.csv")){
   w.WriteLine("mode,tick,kinds,eye_seq,eye_fresh,n_devices,py_mps,py_deg,py_fan,c_mps,c_deg,c_fan,cpp_mps,cpp_deg,cpp_fan");
   foreach(string kind in new[]{"CCD_LINE","ANALOG_VIDEO"}){
    var cfg=Json.Get<Config>(File.ReadAllText(root+"models/NeedleMini/"+kind+".json"));cfg.mode="external";cfg.camera.rgb=true;
    using(var a=new ControllerProcess(root+"runtime/python/python.exe",root+"sdk/guide.py",root+"sdk/needle.py"))
    using(var b=new ControllerProcess(root+"runtime/examples/guide-c.exe",null))
    using(var c=new ControllerProcess(root+"runtime/examples/guide-cpp.exe",null))
    using(var run=new Run(cfg,new FreeSpace())){
      var clock=Stopwatch.StartNew();
      int prev=0,last=-1;
      run.controller=(ports,tick)=>{
       var eye=ports.First(o=>o.kind=="camera");
       if(tick!=++last||ports.Length!=16||ports.Select(o=>o.kind).Distinct().Count()!=7)throw new Exception("cadence");
       if(eye.seq-prev<0||eye.seq-prev>1||eye.fresh!=(eye.seq>prev))throw new Exception("camera sequence");
       prev=eye.seq;
       var pa=a.Step(ports,tick);var pb=b.Step(ports,tick);var pc=c.Step(ports,tick);
       string p=Json.Put(pa);
       if(p!=Json.Put(pb)||p!=Json.Put(pc))throw new Exception(tick+" "+p+" / "+Json.Put(pb)+" / "+Json.Put(pc));
       w.WriteLine(kind+","+tick+","+ports.Select(o=>o.kind).Distinct().Count()+","+eye.seq+","+eye.fresh+","+ports.Length+","+string.Join(",",new[]{pa.speed,pa.steer,pa.fan,pb.speed,pb.steer,pb.fan,pc.speed,pc.steer,pc.fan}));
       return pa;
      };
      for(int i=0;i<3000&&!run.complete;i++)run.Step();
      Console.WriteLine(kind+" "+run.tick+" "+run.judge.state.finish+" "+run.judge.state.completed+" gates in "+clock.ElapsedMilliseconds+" ms");
      if(run.judge.state.completed!=3||run.decisions!=run.tick||prev<run.tick/(kind=="CCD_LINE"?1:8)-4)throw new Exception("course");
    }
   }
  }
 }
}
