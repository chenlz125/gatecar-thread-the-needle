using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
using Math=System.Math;
using Component=SolidWorks.Interop.sldworks.Component2;
public partial class NeedleAssembly : SwKit {
 readonly SwRecipe spec;
 public Dictionary<string,Component> C=new Dictionary<string,Component>();
 public Dictionary<string,string> names=new Dictionary<string,string>();
 public ModelDoc2 model;
 public AssemblyDoc ad;
 public string evidence,assemblyName;
 private double wheelbase;
 public NeedleAssembly(string dir,SwRecipe data,string id):base(dir){
  spec=data; assemblyName=id; wheelbase=spec.items.First(t=>t.id=="FrontBridge").pose[9];
  evidence=Path.Combine(Path.GetDirectoryName(dest),"views_"+id); Directory.CreateDirectory(evidence);
 }
 string V(string file){return Path.Combine(evidence,file);}
 public void Capture(string name,int view=7){
  ad.UpdateBox();View(model,V(name+".bmp"),view);
 }
 static double[] Pose(Component c){return (double[])c.Transform2.ArrayData;}
 public void Batch(Item[] items) {
  string[] paths=items.Select(k=>P(k.part+".SLDPRT")).ToArray();
  Check(paths.All(p=>File.Exists(p)),"Missing model files: "+string.Join(",",paths.Where(p=>!File.Exists(p))));
  var transforms=items.SelectMany(k=>(double[])Tx(k.pose).ArrayData).ToArray();
  var coords=items.Select(k=>"").ToArray();
  object[] comps=(object[])ad.AddComponents3(paths,transforms,coords);
  Check(comps!=null&&comps.Length==items.Length,"Component count after insertion");
  var unused=new List<Component>(comps.Cast<Component>());
  for(int i=0;i<items.Length;i++){
   Item t=items[i]; var expected=(double[])Tx(t.pose).ArrayData;
   Component c=unused.Where(n=>String.Equals(n.GetPathName(),paths[i],StringComparison.OrdinalIgnoreCase)).OrderBy(n=>Pose(n).Take(13).Select((x,j)=>Math.Abs(x-expected[j])).Sum()).FirstOrDefault();
   Check(c!=null,"Missing occurrence "+t.id+" "+paths[i]); unused.Remove(c);
   double[] got=Pose(c);
   Check(got.Take(13).Select((x,j)=>Math.Abs(x-expected[j])).Max()<1e-6,"Transform mismatch "+t.id+" "+Fmt(got)+" vs "+Fmt(expected));
   names[t.id]=c.Name2; C[t.id]=c;
   if(c.IsFixed()!=(t.mode=="anchor")){
    Check(c.Select4(false,null,false),"select fix "+t.id);
    if(t.mode=="anchor")ad.FixComponent();else ad.UnfixComponent();
    model.ClearSelection2(true);
   }
  }
  Check(ad.GetComponentCount(true)==C.Count,"Missing components after batch");
  File.WriteAllText(V("occurrences.json"),js.Serialize(names));
  Log("Inserted "+C.Count+" component instances");
 }
 Face2 Hole(string id,double x,double y,double radius){return Face(C[id],x,y,radius,0,true);}
 Face2 Flat(string id,double z){return Face(C[id],0,0,0,z,false);}
 void Pin(string shaft,string moving,double seat,double origin,double sr=1.5,double mr=1.55) {
  Mate(model,Hole(shaft,0,0,sr),Hole(moving,0,0,mr),1);
  Mate(model,Flat(shaft,seat),Flat(moving,origin),0);
 }
 void Link(string a,double ay,string b,double by,string bar,double reach,double az,double bz){
  Mate(model,Hole(a,-16,ay,1.08),Hole(bar,0,reach,1.08),1);
  Mate(model,Flat(a,az),Flat(bar,bz),0);
  Mate(model,Hole(b,-16,by,1.08),Hole(bar,0,-reach,1.08),1);
 }
 Feature Ref(string id,int idx) {
   var c=C[id]; Feature plane=Plane((ModelDoc2)c.GetModelDoc2(),idx);
   return (Feature)c.GetCorresponding(plane);
 }
 void LocateAxle() {
   Mate2 m=null;
   foreach(int idx in new int[]{0,1,2}){
    model.ClearSelection2(true);
    foreach(string id in new[]{"Base","FrontBridge"}){
      var f=Ref(id,idx);
      Check(f!=null&&f.Select2(true,1),"select plane "+idx+" of "+id);
    }
    int err;
    double d=idx==2?wheelbase*.001:0;
    m=ad.AddMate5(idx==2?5:0,0,false,d,d,d,0,0,0,0,0,false,false,0,out err);
    model.ClearSelection2(true);Check(m!=null&&err==1,"Axle datum mate "+idx+" error "+err);
   }
   Check(model.EditRebuild3(),"Axle rebuild");
   Log("Axle "+Fmt(Pose(C["FrontBridge"])));
   Check(Math.Abs(Pose(C["FrontBridge"])[9]-wheelbase*.001)<1e-6,"wheelbase sign");
   Feature mf=(Feature)m;
   mf.Name="FrontAxleOffset";
   var dd=(DisplayDimension)mf.GetFirstDisplayDimension();
   Check(dd!=null,"No front offset dimension");
   var dim=(Dimension)dd.GetDimension2(0);
   Log("Wheelbase dim "+dim.FullName);
   dim.Name="Wheelbase_mm";
   Check(model.EditRebuild3(),"Wheelbase dimension");
   Log("Parametric mate "+dim.FullName);
 }
 public void Constrain(Item[] items) {
   foreach(var t in items){
    string id=t.id,baseId=t.parent;
    if(t.mode=="anchor")continue;
    Log("mate "+id+" "+t.mode);
    if(id=="FrontBridge"){LocateAxle();}
    else if(t.mode=="lock"){
     if(baseId=="Base"&&(id.StartsWith("Pivot")||id=="Servo"||id.StartsWith("BridgePost")||id.StartsWith("BridgeFastener")||id=="Saddle"||id=="LineCCD"||id=="Analog"))baseId="FrontBridge";
     Mate(model,C[baseId],C[id],16);
    }
    else if(t.mode=="intake")LocateIntake();
    else if(t.mode=="pitch"){Pin(baseId,id,-18,-18,1,1.06);AnglePitch();}
    else if(t.mode=="wheel")Pin(baseId,id,id.StartsWith("Rear")?45:3,0);
    else if(t.mode=="pivot")Pin(baseId,id,10,10);
    else if(t.mode=="horn")Pin(baseId,id,28.6,28.6);
    else if(t.mode=="tie")Link("KnuckleL",-9.3,"KnuckleR",9.3,id,32.7,25,25);
    else if(t.mode=="push")Link("Horn",-9.3,"KnuckleL",-9.3,id,-21,30,30);
    else throw new InvalidDataException(t.mode);
    Check(model.EditRebuild3(),"Mate rebuild "+id);
    var actual=Pose(C[id]); var target=(double[])Tx(t.pose).ArrayData;
    Check(actual.Skip(9).Take(3).Select((x,j)=>Math.Abs(x-target[j+9])).Max()<1e-4,"Mate moved "+id+" to "+Fmt(actual));
   }
 }
 public void Variants() {
  var cm=model.ConfigurationManager;
  cm.ActiveConfiguration.Name="CCD_LINE";
  Check(cm.ActiveConfiguration.Name=="CCD_LINE","Configuration name");
  var alt=cm.AddConfiguration2("ANALOG_VIDEO","Analog video","",0,"","",true);
  Check(alt!=null,"Analog config");
  foreach(string mode in new[]{"ANALOG_VIDEO","CCD_LINE"}){
    if(cm.ActiveConfiguration.Name!=mode)Check(model.ShowConfiguration2(mode),"config "+mode);
    string disabled=mode=="ANALOG_VIDEO"?"LineCCD":"Analog";
    var part=ad.GetComponentByName(names[disabled]);
    int code=part.SetSuppression2(0);
    Check(part.IsSuppressed(),"suppress "+disabled+" code "+code);
    var other=ad.GetComponentByName(names[disabled=="Analog"?"LineCCD":"Analog"]);
    Check(!other.IsSuppressed(),"No active camera "+mode);
    Check(model.EditRebuild3(),"config rebuild "+mode);
  }
 }
 public void Bind(string name) {
  model=Open(P(name+".SLDASM"),2);ad=(AssemblyDoc)model;
  names=js.Deserialize<Dictionary<string,string>>(File.ReadAllText(V("occurrences.json")));
  Refs();
 }
 public void Refs(){
   C.Clear();
   foreach(var kv in names){var v=ad.GetComponentByName(kv.Value);Check(v!=null,"relink "+kv.Key);C[kv.Key]=v;}
 }
 public void Move(double leftDegrees) {
   double rad=leftDegrees*Math.PI/180,co=Math.Cos(rad),sn=Math.Sin(rad);
   var pose=new[]{co,sn,0,-sn,co,0,0,0,1,wheelbase,0,0};
   var h=C["Horn"];Check(h.SetTransformAndSolve2(Tx(pose)),"solver horn "+leftDegrees);
   Check(model.EditRebuild3(),"solver rebuild");
   double real=Angle("Horn");
   Check(Math.Abs(real-leftDegrees)<.05,"Horn "+leftDegrees+" -> "+real);
 }
 public double Angle(string id){double[] p=Pose(C[id]);return Math.Atan2(-p[2],p[0])*180/Math.PI;}
 public int Interference(string title){
  InterferenceDetectionMgr im=ad.InterferenceDetectionManager;
  try{
   im.TreatCoincidenceAsInterference=false;im.IncludeMultibodyPartInterferences=true;im.IgnoreHiddenBodies=false;
   object[] pairs=(object[])im.GetInterferences()??new object[0];
   var reverse=names.ToDictionary(k=>k.Value,k=>k.Key);
   List<string> hits=new List<string>();
   foreach(Interference hit in pairs){
     var parts=((object[])hit.Components??new object[0]).Cast<Component2>().Select(c=>reverse.ContainsKey(c.Name2)?reverse[c.Name2]:c.Name2).ToArray();
     hits.Add(string.Join("/",parts)+" "+(hit.Volume*1e9).ToString("G5")+" mm3");
   }
   File.WriteAllLines(V(title+"_contacts.txt"),hits);
   Log(title+" interferences "+hits.Count+" "+string.Join("; ",hits.Take(15)));
   return hits.Count;
  }finally{im.Done();}
 }
 public void Exercise(bool full){
   foreach(double pos in new double[]{0,10,20,32,15,0,-10,-21.003505,-10,0}){
    DriveServo(pos);double l=Angle("KnuckleL"),r=Angle("KnuckleR");
    Log("motion "+pos+" left "+l+" right "+r);
    Check(Math.Abs(l-pos)<.05&&Math.Abs(Angle("FrontL")-l)<.05&&Math.Abs(Angle("FrontR")-r)<.05,"linkage motion");
    if(pos==32||pos < -20){
     string title=pos>0?"Left":"Right";Capture(title,5);Interference(title);
    }
   }
   Capture("Iso");Capture("Top",5);Capture("Front",1);Capture("Side",4); Interference("Straight");
   if(full){
     Check(model.ShowConfiguration2("ANALOG_VIDEO"),"other config");Refs();
     Check(C["LineCCD"].IsSuppressed()&&!C["Analog"].IsSuppressed(),"analog select");
     Capture("Analog"); Interference("Analog");
     Check(model.ShowConfiguration2("CCD_LINE"),"ccd config");Refs();
     Check(!C["LineCCD"].IsSuppressed()&&C["Analog"].IsSuppressed(),"ccd select");
   }
 }
 public void Build(bool full) {
   string file=P(assemblyName+".SLDASM");
   Check(!File.Exists(file),"Refusing overwrite "+file);
   app.CommandInProgress=true;
   model=New(2);ad=(AssemblyDoc)model;
   Item[] items=full?spec.items:spec.items.Take(23).ToArray();
   Batch(items);
   Capture("Before");
   Constrain(items);
   ControlMate();if(full)Variants();
   Capture("Assembled");
   Save(model,file);Close(model);model=null;
   Bind(assemblyName);
   Exercise(full);Log("PASS "+assemblyName);
 }
 [STAThread] static int Main(string[] args){
   try{
    string cwd=AppDomain.CurrentDomain.BaseDirectory;
    var spec=js.Deserialize<SwRecipe>(File.ReadAllText(Path.Combine(cwd,"assembly.json"),Encoding.UTF8));
    string id=args.Length>0?args[0]:"Trial_"+DateTime.Now.ToString("HHmmss");
    Check(System.Text.RegularExpressions.Regex.IsMatch(id,"^[A-Za-z][A-Za-z0-9_]+$"),"assembly id");
    using(var k=new NeedleAssembly(args.Length>=3?args[2]:Path.Combine(cwd,"model"),spec,id)){
      if(args.Length>=3) k.evidence=Path.Combine(cwd,"views_"+id);
      if(args.Length>=2&&(args[1]=="scan"||args[1]=="quick"))k.Scan(args[1]=="quick");
      else if(args.Length>=2&&(args[1]=="tilt"||args[1]=="bracket"))k.TiltTest(args[1]=="tilt");
      else if(args.Length>=2&&args[1]=="test"){k.Bind(id);k.Exercise(k.names.ContainsKey("Analog"));}
      else k.Build(args.Length>=2&&args[1]=="full");
    }
    return 0;
   }catch(Exception ex){Console.Error.WriteLine(ex);return 2;}
 }
}
