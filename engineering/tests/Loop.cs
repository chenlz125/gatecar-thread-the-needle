using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Web.Script.Serialization;
using Needle;
class Loop {
 static void Main(){
  foreach(string kind in new[]{"CCD_LINE","ANALOG_VIDEO"}){
   var cfg=new JavaScriptSerializer().Deserialize<Config>(File.ReadAllText("work/plugin/models/NeedleMini/"+kind+".json"));
   using(var run=new Run(cfg,new FreeSpace())){
    var timer=Stopwatch.StartNew();
    double min=1;
    for(int j=0;j<3000&&!run.complete;j++){
     run.Step();var c=run.drive.car;min=Math.Min(min,c.gap);
     if(j%400==0||run.complete)Console.WriteLine("{0:F3}s x= {1:F4} y= {2:F4} yaw={3:F4} speed={4:F3} {5}",run.time,c.x,c.y,c.yaw,c.speed,run.judge.state.completed);
    }
    Console.WriteLine("{0} gap {1:F3} mm took {2} ms",kind,min*1000,timer.ElapsedMilliseconds);
    foreach(var e in run.judge.history)Console.WriteLine(e.tick+" "+e.id+" "+e.type);
   }
  }
 }
}
