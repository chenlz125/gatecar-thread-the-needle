using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
using Math=System.Math;
public partial class NeedleAssembly {
 static double Other(double v){
   double a=v*Math.PI/180,lo=0,hi=a;
   double x=88-16*Math.Cos(a)+9.3*Math.Sin(a),y=42-16*Math.Sin(a)-9.3*Math.Cos(a);
   for(int i=0;i<50;i++){
     double t=(lo+hi)*.5,dx=x-(88-16*Math.Cos(t)-9.3*Math.Sin(t)),dy=y-(-42-16*Math.Sin(t)+9.3*Math.Cos(t));
     if(dx*dx+dy*dy>65.4*65.4)hi=t;else lo=t;
   }
   return (lo+hi)*90/Math.PI;
 }
 void SelectCfg(string config) {
  if(model.ConfigurationManager.ActiveConfiguration.Name!=config) Check(model.ShowConfiguration2(config),"cfg "+config);
  Refs();Check(model.EditRebuild3(),"Rebuild "+config);
  Check(C["LineCCD"].IsSuppressed()==(config=="ANALOG_VIDEO")&&C["Analog"].IsSuppressed()==(config=="CCD_LINE"),"Incorrect camera");
 }
 void Structural(string config){
   Check(model.ForceRebuild3(false),"SW reports rebuild errors");
   var featureErrors=new List<string>();
   Action<Feature> inspect=delegate(Feature p){
    bool w;int code=p.GetErrorCode2(out w);
    if(code!=0)featureErrors.Add(p.Name+":"+code+(w?" warning":" error"));
   };
   for(Feature p=(Feature)model.FirstFeature();p!=null;p=(Feature)p.GetNextFeature()){
     inspect(p);
     if(p.GetTypeName2()=="MateGroup")for(Feature sub=(Feature)p.GetFirstSubFeature();sub!=null;sub=(Feature)sub.GetNextSubFeature())inspect(sub);
   }
   Log("feature status "+string.Join(" | ",featureErrors));Check(!featureErrors.Any(q=>q.EndsWith(" error")),"feature error");
   var axleMate=(Feature)ad.FeatureByName("FrontAxleOffset");
   Dimension spacing=((DisplayDimension)axleMate.GetFirstDisplayDimension()).GetDimension2(0);
   Log("Driving dimension "+spacing.FullName+" "+spacing.SystemValue*1000);
   foreach(double length in new double[]{88.5,88}){
    Check(spacing.SetSystemValue3(length*.001,1,null)==0,"change axle dimension");
    Check(model.EditRebuild3(),"Wheelbase");
    double x=Pose(C["PivotL"])[9]*1000;
    Log("wheelbase "+length+" -> "+x+" camera="+1000*Pose(C[config=="CCD_LINE"?"LineCCD":"Analog"])[9]);
    Check(Math.Abs(x-length)<.005,"Wheelbase mismatch");
   }
   foreach(string id in new[]{"FrontL","FrontR","RearL","RearR"}){
     var t=Pose(C[id]);double[] p=(double[])t.Clone();
     double a=.45;
     for(int i=0;i<3;i++){p[i]=t[i]*Math.Cos(a)+t[3+i]*Math.Sin(a);p[3+i]=t[3+i]*Math.Cos(a)-t[i]*Math.Sin(a);}
     Check(C[id].SetTransformAndSolve2(mu.CreateTransform(p))&&model.EditRebuild3(),"spin "+id);
     double actual=Math.Acos(Math.Min(1,t.Take(3).Zip(Pose(C[id]),(v,e)=>v*e).Sum()));
     Log("wheel spin "+id+" "+actual);
     Check(Math.Abs(a-actual)<.001,"spin refused "+id);
     Check(C[id].SetTransformAndSolve2(mu.CreateTransform(t))&&model.EditRebuild3(),"reset spin "+id);
   }
   foreach(var t in C){
     string refName=t.Value.GetPathName();
     if(t.Value.IsSuppressed()){
       Check(File.Exists(P(Path.GetFileName(refName))),"suppressed counterpart is missing "+t.Key);
       Log(t.Key+" suppressed; verified presence by filename, resolved by its active configuration");
       continue;
     }
     var actual=(ModelDoc2)t.Value.GetModelDoc2();
     Check(actual!=null&&Path.GetFullPath(actual.GetPathName()).StartsWith(dest+"\\",StringComparison.OrdinalIgnoreCase),"outside "+t.Key+" "+refName);
   }
   int stat;
   double[] mass=(double[])model.Extension.GetMassProperties2(2,out stat,false);Check(stat==0,"mass "+stat);
   File.WriteAllText(V("mass_"+config+".json"),js.Serialize(mass));
   Log("mass "+Fmt(mass));
 }
 public void Scan(bool quick) {
  app.CommandInProgress=true;Bind(assemblyName);
  Log(string.Join(" / ",(string[])model.GetModelViewNames()));
  foreach(string cfg in new[]{"CCD_LINE","ANALOG_VIDEO"}){
   SelectCfg(cfg);if(quick){Structural(cfg);Capture("QA_"+cfg,7);continue;}
   string path=V(cfg+"_scan.csv");
   var positions=new List<double>();positions.Add(0);positions.AddRange(new double[]{8,16,24});
   for(int i=64;i>=-64;i--)positions.Add(i*.5);
   positions.AddRange(new double[]{-24,-16,-8,0});
   using(var sw=new StreamWriter(path,false,Encoding.UTF8)){
    sw.AutoFlush=true;
    sw.WriteLine("index,command_inner_deg,horn_deg,knuckle_L,knuckle_R,wheel_L,wheel_R,outer_exact,outer_ideal,ideal_err,interferences");
    int idx=0;
    foreach(double a in positions){
     double other=Other(Math.Abs(a));double left=a>=0?a:-other,right=a<=0?a:other;
     DriveServo(left);
     double l=Angle("KnuckleL"),r=Angle("KnuckleR"),fl=Angle("FrontL"),fr=Angle("FrontR");
     double expected=Math.Atan(88*Math.Tan(Math.Abs(a)*Math.PI/180)/(88+84*Math.Tan(Math.Abs(a)*Math.PI/180)))*180/Math.PI;
     string label=cfg+"_"+idx.ToString("D3");
     Log("checking "+label);
     int n=Interference(label);
     if(a%2==0)Capture(label,5);
     sw.WriteLine(Fmt(new[]{(double)idx,a,Angle("Horn"),l,r,fl,fr,other,expected,Math.Abs(expected-other),n}));sw.Flush();
     Check(Math.Abs(l-left)<.05&&Math.Abs(r-right)<.05&&Math.Abs(fl-l)<.05&&Math.Abs(fr-r)<.05,"SW angle failed "+a);
     idx++;
    }
   }
  }
 }
}
