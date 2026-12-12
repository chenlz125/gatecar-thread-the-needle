using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Reflection;
class Parts:SwKit {
 public Parts(string dir):base(dir){}
 public static bool SameRecipe(PartSpec a,PartSpec b){
  if(a.id!=b.id||a.color!=b.color||a.label!=b.label||a.grams!=b.grams||a.profiles.Length!=b.profiles.Length)return false;
  for(int i=0;i<a.profiles.Length;i++){
    Profile x=a.profiles[i],y=b.profiles[i];
    if(x.title!=y.title||x.color!=y.color||x.z!=y.z||x.h!=y.h||x.merge!=y.merge||x.loops.Length!=y.loops.Length)return false;
    for(int j=0;j<x.loops.Length;j++)if(!x.loops[j].SequenceEqual(y.loops[j]))return false;
  }
  return true;
 }
 [STAThread] static int Main(string[] args){
   var cwd=AppDomain.CurrentDomain.BaseDirectory;
   var recipe=js.Deserialize<SwRecipe>(File.ReadAllText(Path.Combine(cwd,"assembly.json"),Encoding.UTF8));
   int done=0;
   try {
    using(var kit=new Parts(Path.Combine(cwd,"model"))){
     kit.app.CommandInProgress=true;
     foreach(var spec in recipe.parts){
      if(args.Length>0&&!args.Contains(spec.id))continue;
      if(File.Exists(kit.PartFile(spec))){
       Check(File.Exists(kit.PartFile(spec)+".recipe") && SameRecipe(js.Deserialize<PartSpec>(File.ReadAllText(kit.PartFile(spec)+".recipe")),spec),"Changed geometry for "+spec.id+"; move previous artefact aside first.");
       continue;
      }
      kit.Make(spec);
      File.WriteAllText(kit.PartFile(spec)+".recipe",js.Serialize(spec));done++;
     }
    }
    Log("PASS "+done+" parts created");return 0;
   }catch(Exception e){ Console.Error.WriteLine(e);return 2; }
 }
}
