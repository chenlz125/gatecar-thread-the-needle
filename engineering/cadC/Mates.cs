// Enumerate resolved mates on a read-only, separate copy of the packed assembly.
using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
class Mates : SwKit {
 public Mates(string dest):base(dest){}
 string Csv(string s){return "\""+s.Replace("\"","\"\"")+"\"";}
 void Test(string outdir){
  var d=Open(P("NeedleMini.SLDASM"),2);
  foreach(string cfg in new[]{"CCD_LINE","ANALOG_VIDEO"}){
   if(d.ConfigurationManager.ActiveConfiguration.Name!=cfg)Check(d.ShowConfiguration2(cfg),"configuration "+cfg);
   Check(d.ForceRebuild3(false),"rebuild "+cfg);
   int count=0,err=0,active=0; HashSet<string> hits=new HashSet<string>();
   var table=new List<string>{"configuration,name,type,code,suppressed,error,warning,components"};
   for(Feature root=d.FirstFeature() as Feature;root!=null;root=root.GetNextFeature() as Feature){
    if(root.GetTypeName2()!="MateGroup")continue;
    for(Feature f=root.GetFirstSubFeature() as Feature;f!=null;f=f.GetNextSubFeature() as Feature){
     Mate2 mate=f.GetSpecificFeature2() as Mate2;
     if(mate==null)continue;
     bool warning=false;
     int code=f.GetErrorCode2(out warning);
     bool off=f.IsSuppressed();
     if(!off && code!=0)err++;
     List<string> names=new List<string>();
     for(int i=0;i<mate.GetMateEntityCount();i++){
      var entity=mate.MateEntity(i);
      var comp=entity==null?null:entity.ReferenceComponent;
      names.Add(comp==null?"<datum>":comp.Name2);
     }
     count++;
     if(!off){hits.Add(f.Name);active++;}
     table.Add(string.Join(",",cfg,Csv(f.Name),Csv(f.GetTypeName2()),mate.Type.ToString(),off.ToString(),code.ToString(),warning.ToString(),Csv(string.Join(" / ",names))));
    }
   }
   File.WriteAllLines(Path.Combine(outdir,cfg+"-mates.csv"),table,new UTF8Encoding(true));
   Log(cfg+" mates "+count+" active "+active+" nonzero errors/warnings "+err);
   Check(err==0&&count>50&&hits.Contains("SteerInput90")&&hits.Contains("CameraPitch90")&&hits.Contains("IntakeDatum"),"unresolved mates");
  }
 }
 [STAThread] public static int Main(){
  try{
   string here=AppDomain.CurrentDomain.BaseDirectory;
   string dest=Path.GetFullPath(Path.Combine(here,@"..\testout\mates_"+DateTime.Now.ToString("yyyyMMdd_HHmmss")));
   Directory.CreateDirectory(dest);
   foreach(string src in Directory.GetFiles(Path.Combine(here,@"..\release\SWC"),"*.SLD*"))File.Copy(src,Path.Combine(dest,Path.GetFileName(src)));
   using(var k=new Mates(dest))k.Test(Path.Combine(here,@"..\reports"));
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e);return 2;}
 }
}
