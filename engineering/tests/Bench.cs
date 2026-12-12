using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Web.Script.Serialization;
using Needle;
class Bench {
 static void Main(string[] args) {
   foreach(string kind in new[]{"CCD_LINE","ANALOG_VIDEO"}){
    var cfg=new JavaScriptSerializer().Deserialize<Config>(File.ReadAllText("work/plugin/models/NeedleMini/"+kind+".json"));
    cfg.Check();var f=new Field(cfg.map);
    var b=new Bank(cfg,f);var car=new Car{x=.38,y=1.6};
    var timer=Stopwatch.StartNew();
    for(int t=1;t<=1000;t++){b.Tick(car,f.gates[0],t);}
    Console.WriteLine("{0} 5s simulated took {1} ms",kind,timer.ElapsedMilliseconds);
    foreach(var p in b.ports){
      var o=p.current;Console.WriteLine("{0}: #{1}/{2} queue {3} ({4}) {5}",p.d.id,p.samples,p.delivered,p.peak,o.status,string.Join(" ",o.data.Take(7)));
      if(p.camera!=null){
        File.WriteAllBytes("work/tests/"+kind+".raw",o.pixels);
        Console.WriteLine("range {0} - {1}",o.pixels.Min(),o.pixels.Max());
      }
    }
   }
 }
}
