using System;
using System.IO;
using System.Linq;
using System.Web.Script.Serialization;
class RecipeCheck{
 static void Main(){
   var js=new JavaScriptSerializer();
   var cwd=AppDomain.CurrentDomain.BaseDirectory;
   var recipe=js.Deserialize<SwRecipe>(File.ReadAllText(Path.Combine(cwd,"assembly.json")));
   foreach(var spec in recipe.parts){
     var file=Path.Combine(cwd,"model",spec.id+".SLDPRT.recipe");
     if(!File.Exists(file))continue;
     string a=js.Serialize(spec),b=js.Serialize(js.Deserialize<PartSpec>(File.ReadAllText(file)));
     if(a==b)continue;
     int i=0;while(i<Math.Min(a.Length,b.Length)&&a[i]==b[i])i++;
     int at=Math.Max(0,i-20);
     Console.WriteLine(spec.id+" ["+i+"] expected="+a.Substring(at,Math.Min(70,a.Length-at))+" actual="+b.Substring(at,Math.Min(70,b.Length-at)));
   }
 }
}
