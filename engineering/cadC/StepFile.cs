using System;
using System.IO;
using System.Linq;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
class StepFile:SwKit {
 StepFile(string folder):base(folder){}
 void Export(){
   var output=Path.Combine(Path.GetDirectoryName(dest),"native");
   Directory.CreateDirectory(output);
   app.CommandInProgress=true;
   Check(app.GetOpenDocumentByName(P("NeedleMini.SLDASM"))==null,"The assembly is already open.");
   var doc=Open(P("NeedleMini.SLDASM"),2);
   foreach(var cfg in new[]{"CCD_LINE","ANALOG_VIDEO"}){
    if(doc.ConfigurationManager.ActiveConfiguration.Name!=cfg)Check(doc.ShowConfiguration2(cfg),"activate STEP "+cfg);
    Check(doc.ForceRebuild3(false),"STEP rebuild");
    Check(((object[])((AssemblyDoc)doc).GetComponents(false)).Cast<Component2>().Count(c=>!c.IsSuppressed())==68,"Unexpected active count");
    string file=Path.Combine(output,cfg+".step");
    Check(!File.Exists(file),"STEP file exists");
    Save(doc,file);Log("STEP "+cfg+" "+new FileInfo(file).Length+" bytes");
    Check(String.Equals(doc.GetPathName(),P("NeedleMini.SLDASM"),StringComparison.OrdinalIgnoreCase),"Native model path changed");
   }
 }
 [STAThread]public static int Main(){
  try{
   using(var k=new StepFile(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"model")))k.Export();
   return 0;
  }catch(Exception x){Console.Error.WriteLine(x);return 2;}
 }
}
