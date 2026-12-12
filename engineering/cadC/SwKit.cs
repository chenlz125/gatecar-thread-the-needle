// Native SOLIDWORKS 2026 automation. Coordinates in mm outside the interop boundary.
using System;
using System.Linq;
using System.Text;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using SolidWorks.Interop.sldworks;
using Path = System.IO.Path;
using File = System.IO.File;
using Math = System.Math;
public class Profile {
 public string title,color;
 public double z,h;
 public double[][] loops;
 public bool merge;
}
public class PartSpec {
 public string id,label,color;
 public double grams;
 public Profile[] profiles;
}
public class Item {
 public string part,id,mode;
 public double[] pose;
 public string parent;
 public string config;
}
public class SwRecipe {
 public PartSpec[] parts;
 public Item[] items;
 public string product;
}
public class SwKit:IDisposable {
 public SldWorks app;
 public MathUtility mu;
 public string dest;
 public List<ModelDoc2> docs=new List<ModelDoc2>();
 public HashSet<string> original=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
 public static JavaScriptSerializer js=new JavaScriptSerializer{MaxJsonLength=256*1024*1024,RecursionLimit=80};
 public string templates=Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.CommonApplicationData),@"SOLIDWORKS\SOLIDWORKS 2026\templates");
 public bool owned=false;
 private bool oldProgress;
 private string prevActive;
 public static void Check(bool yes,string message){ if(!yes)throw new InvalidOperationException(message); }
 public static void Log(string text){Console.WriteLine(DateTime.Now.ToString("HH:mm:ss")+"  "+text);}
 public static string Fmt(double[] vec){return vec==null?"null":string.Join(",",vec.Select(v=>v.ToString("G7",CultureInfo.InvariantCulture)).ToArray());}
 public SwKit(string dir) {
   System.Threading.Thread.CurrentThread.CurrentCulture=CultureInfo.InvariantCulture;
   dest=Path.GetFullPath(dir); Directory.CreateDirectory(dest);
   try {app=(SldWorks)Marshal.GetActiveObject("SldWorks.Application");}
   catch(COMException e){
     if(e.ErrorCode!=unchecked((int)0x800401E3))throw;
     if(System.Diagnostics.Process.GetProcessesByName("SLDWORKS").Any(p=>p.MainWindowHandle!=IntPtr.Zero))throw new Exception("Interactive SW instance is busy. Wait for the active instance.");
     app=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34")); app.UserControl=true; owned=false;
   }
   ModelDoc2 active=app.ActiveDoc as ModelDoc2;
   if(active!=null) prevActive=active.GetTitle();
   foreach(ModelDoc2 doc in (object[])app.GetDocuments()??new object[0])original.Add(doc.GetTitle());
   mu=(MathUtility)app.GetMathUtility();
   oldProgress=app.CommandInProgress;
   Log("SOLIDWORKS "+app.RevisionNumber()+" PID "+app.GetProcessID()+" existing documents "+original.Count);
 }
 public void Dispose(){
   for(int i=docs.Count-1;i>=0;i--)Close(docs[i]);
   if(!String.IsNullOrEmpty(prevActive)){
     int e=0; app.ActivateDoc3(prevActive,false,2,ref e);
   }
   app.CommandInProgress=oldProgress;
   if(owned&&app.GetDocumentCount()==0)app.ExitApp();
 }
 public void Close(ModelDoc2 d){
   if(d==null||!docs.Remove(d))return;
   try{string name=d.GetTitle(); if(!original.Contains(name))app.CloseDoc(name);}
   catch(COMException e){Log("Close "+e.Message);}
 }
 public ModelDoc2 New(int type) {
   string path=Path.Combine(templates,type==1?"gb_part.prtdot":type==2?"gb_assembly.asmdot":"gb_a3.drwdot");
   Check(File.Exists(path),"Template not found "+path);
   ModelDoc2 doc=(ModelDoc2)app.NewDocument(path,0,0,0);
   Check(doc!=null,"Empty new document "+path);docs.Add(doc);return doc;
 }
 public ModelDoc2 Open(string path,int type,bool readOnly=true) {
   path=Path.GetFullPath(path);Check(File.Exists(path),"Missing "+path);
   ModelDoc2 prior=(ModelDoc2)app.GetOpenDocumentByName(path);
   if(prior!=null){Check(String.Equals(prior.GetPathName(),path,StringComparison.OrdinalIgnoreCase),"Another file is open with this name "+path);return prior;}
   int e=0,w=0; ModelDoc2 doc=app.OpenDoc6(path,type,readOnly?3:1,"",ref e,ref w);
   if(doc!=null)docs.Add(doc);
   Check(doc!=null && e==0,"Open error "+path+" e="+e+" w="+w);
   if(w!=0)Log("Open warning "+w+" "+path);
   return doc;
 }
 public static void Save(ModelDoc2 doc,string path) {
   int e=0,w=0;
   Check(doc.EditRebuild3(),"Rebuild error "+doc.GetTitle());
   doc.ClearSelection2(true);
   bool ok=doc.Extension.SaveAs3(Path.GetFullPath(path),0,1,null,null,ref e,ref w);
   Check(ok&&e==0&&File.Exists(path),"Save "+path+" errors="+e+" warnings="+w);
   if(w!=0)Log("Save warning "+w+" "+path);
 }
 public static double[] Color(string s) {
   int n=Convert.ToInt32(s.TrimStart('#'),16);
   return new double[]{((n>>16)&255)/255.0,((n>>8)&255)/255.0,(n&255)/255.0,.45,.72,.29,.34,0,0};
 }
 public static Feature Plane(ModelDoc2 doc,int index=0) {
   for(Feature f=(Feature)doc.FirstFeature();f!=null;f=(Feature)f.GetNextFeature())
     if(f.GetTypeName2()=="RefPlane" && index--==0)return f;
   throw new Exception("Missing plane");
 }
 public static void Loop(SketchManager sk,double[] a) {
   if(a.Length==3){
     Check(sk.CreateCircleByRadius(a[0]*.001,a[1]*.001,0,a[2]*.001)!=null,"circle");return;
   }
   Check(a.Length>=6 && a.Length%2==0,"Invalid sketch");
   for(int i=0;i<a.Length;i+=2){
      int j=(i+2)%a.Length;
      Check(sk.CreateLine(a[i]*.001,a[i+1]*.001,0,a[j]*.001,a[j+1]*.001,0)!=null,"line "+i);
   }
 }
 public static Feature Boss(ModelDoc2 doc,Feature plane,Profile profile) {
   doc.ClearSelection2(true);
   Check(plane.Select2(false,0),"Select front plane");
   SketchManager sk=doc.SketchManager;
   sk.InsertSketch(true);
   Check(sk.ActiveSketch!=null,"Begin sketch");
   sk.AddToDB=true; sk.DisplayWhenAdded=false;
   try { foreach(double[] loop in profile.loops)Loop(sk,loop); }
   finally {sk.DisplayWhenAdded=true;sk.AddToDB=false;}
   Feature f=doc.FeatureManager.FeatureExtrusion2(true,false,false,0,0,profile.h*.001,0,false,false,false,false,0,0,false,false,false,false,profile.merge,true,true, Math.Abs(profile.z)<1e-8?0:3,Math.Abs(profile.z)*.001,profile.z<0);
   Check(f!=null,"Extrude "+profile.title);
   bool warn; int err=f.GetErrorCode2(out warn);
   Check(err==0||warn,"Feature "+profile.title+" failed "+err);
   f.Name=profile.title;
   Check(f.Name==profile.title,"Feature name "+profile.title);
   doc.ClearSelection2(true);
   return f;
 }
 public static double[] Bbox(PartDoc p) {
   object[] bodies=(object[])p.GetBodies2(0,false);
   Check(bodies!=null && bodies.Length>0,"No solids");
   double[] res={1e6,1e6,1e6,-1e6,-1e6,-1e6};
   foreach(Body2 b in bodies)for(int i=0;i<6;i++){
    double[] v={0,0,0}; double s=i<3?-1:1;
    v[i%3]=s;double x,y,z;
    Check(b.GetExtremePoint(v[0],v[1],v[2],out x,out y,out z),"Failed extrema");
    double m=(i%3==0?x:i%3==1?y:z)*1000;
    res[i]=s*Math.Max(s*res[i],s*m);
   }
   return res;
 }
 public string P(string filename){return Path.Combine(dest,filename);}
 public string PartFile(PartSpec spec){return P(spec.id+".SLDPRT");}
 public void Make(PartSpec spec) {
   string path=PartFile(spec);
   Check(!File.Exists(path),"Refusing to overwrite existing part "+path);
   ModelDoc2 doc=New(1); PartDoc p=(PartDoc)doc;
   try{
    Feature plane=Plane(doc);
    doc.MaterialPropertyValues=Color(spec.color);
    int idx=0;
    foreach(Profile prof in spec.profiles){
      Feature f=Boss(doc,plane,prof);
      if(!String.IsNullOrEmpty(prof.color)){
        object[] faces=(object[])f.GetFaces();
        Check(faces!=null && faces.Length>0, "no faces "+prof.title);
        foreach(Face2 face in faces)face.MaterialPropertyValues=Color(prof.color);
      }
      idx++;
    }
    Check(doc.EditRebuild3(),"Part rebuild "+spec.id);
    double[] box=Bbox(p);
    if(spec.grams>0) {
      int status=0;
      double[] mass=(double[])doc.Extension.GetMassProperties2(2,out status,false);
      Check(mass!=null&&mass[3]>0, "volume "+spec.id);
      double rho=spec.grams*.001/mass[3];
      doc.SetUserPreferenceDoubleValue(7,rho);doc.EditRebuild3();
      mass=(double[])doc.Extension.GetMassProperties2(2,out status,false);
      if(Math.Abs(mass[5]*1000-spec.grams)>.001){
        MassProperty prop=doc.Extension.CreateMassProperty();
        prop.UseSystemUnits=true;prop.OverrideMass=true;
        bool set=prop.SetOverrideMassValue(spec.grams*.001,2,null);
        mass=(double[])doc.Extension.GetMassProperties2(2,out status,false);
        Check(set&&Math.Abs(mass[5]*1000-spec.grams)<.001,"Check mass "+spec.id+" got "+Fmt(mass));
      }
      Log("Nominal mass "+(mass[5]*1000).ToString("F3")+" g; equivalent density "+rho.ToString("F1"));
    }
    Log(spec.id+" ("+idx+") "+Fmt(box));
    doc.ShowNamedView2("",7);doc.ViewZoomtofit2();
    Save(doc,path);
    Check(String.Equals(doc.GetPathName(),path,StringComparison.OrdinalIgnoreCase),"Wrong path after save");
   }finally{Close(doc);}
 }
 public MathTransform Tx(double[] pose) {
   // CAD assembly world is X forward, Y up, Z right. Input basis rows in car X,Y-left,Z-up.
   double[] a=new double[16];
   for(int i=0;i<4;i++){
     double k=i==3?.001:1;
     a[i*3]=pose[i*3]*k;a[i*3+1]=pose[i*3+2]*k;a[i*3+2]=-pose[i*3+1]*k;
   }
   a[12]=1;return (MathTransform)mu.CreateTransform(a);
 }
 public static void View(ModelDoc2 doc,string file,int id=7){
   doc.ClearSelection2(true);doc.ShowNamedView2("",id);doc.ViewZoomtofit2();doc.GraphicsRedraw2();
   Check(doc.SaveBMP(Path.GetFullPath(file),1400,1000),"Saving screenshot "+file);
 }
 public static void Activate(SldWorks sw,ModelDoc2 doc){
   int e=0; ModelDoc2 a=(ModelDoc2)sw.ActivateDoc3(doc.GetTitle(),false,2,ref e);
   Check(e==0&&a!=null,"Activate failed "+e);
 }
 public Component2 Add(ModelDoc2 assy,string part,double[] pose,bool anchor){
   string path=P(part+".SLDPRT");
   ModelDoc2 p=Open(path,1);
   Activate(app,assy);
   AssemblyDoc ad=(AssemblyDoc)assy;
   Component2 c=ad.AddComponent5(path,0,"",false,"",pose[9]*.001,pose[11]*.001,-pose[10]*.001);
   Check(c!=null,"Add part "+part);
   if(c.IsFixed()){Check(c.Select4(false,null,false),"unfix");ad.UnfixComponent();}
   c.Transform2=Tx(pose);
   Check(c.Transform2!=null,"transform");
   double[] got=(double[])c.Transform2.ArrayData,want=(double[])Tx(pose).ArrayData;
   Check(!got.Take(13).Where((t,i)=>Math.Abs(t-want[i])>1e-6).Any(),"Placement "+part+" "+Fmt(got));
   if(anchor){Check(c.Select4(false,null,false),"anchor");ad.FixComponent();Check(c.IsFixed(),"anchor fixed");}
   assy.ClearSelection2(true);
   if(docs.Contains(p))Close(p);
   return c;
 }
 public static Face2 Face(Component2 c,double x,double y,double radius,double z,bool cylinder) {
   PartDoc p=(PartDoc)c.GetModelDoc2();
   double best=0; Face2 pick=null;
   foreach(Body2 b in (object[])p.GetBodies2(0,false)){
    foreach(Face2 f in (object[])b.GetFaces()){
     Surface surf=(Surface)f.GetSurface();
     if(cylinder && surf.IsCylinder()){
       double[] v=(double[])surf.CylinderParams;
       if(Math.Abs(v[0]*1000-x)>.001||Math.Abs(v[1]*1000-y)>.001||Math.Abs(v[6]*1000-radius)>.001||Math.Abs(v[5])<.99999)continue;
     }else if(!cylinder && surf.IsPlane()){
       double[] v=(double[])surf.PlaneParams;
       if(Math.Abs(v[2])<.99999||Math.Abs(v[5]*1000-z)>.001)continue;
     }else continue;
     if(f.GetArea()>best){pick=f;best=f.GetArea();}
    }
   }
   Check(pick!=null,"Face missing "+c.Name2+" ["+x+","+y+","+radius+","+z+"]");
   Face2 e=(Face2)c.GetCorresponding(pick);
   Check(e!=null,"Corresponding face "+c.Name2);return e;
 }
 public static Mate2 Mate(ModelDoc2 doc,object a,object b,int type,bool lockRot=false,double gap=0) {
   doc.ClearSelection2(true);
   SelectionMgr sm=(SelectionMgr)doc.SelectionManager;
   SelectData sd=sm.CreateSelectData();sd.Mark=1;
   foreach(object o in new object[]{a,b}){
    bool ok=(o is Component2)?((Component2)o).Select4(true,sd,false):((Entity)o).Select4(true,sd);
    Check(ok,"mate selection");
   }
   int err;
   Mate2 m=((AssemblyDoc)doc).AddMate5(type,2,false,gap,gap,gap,0,0,0,0,0,false,lockRot,0,out err);
   doc.ClearSelection2(true);
   Check(m!=null&&err==1,"Mate type "+type+" error "+err);
   return m;
 }
}
