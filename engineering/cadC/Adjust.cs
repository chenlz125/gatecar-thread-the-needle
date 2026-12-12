using System;
using System.IO;
using System.Linq;
using System.Globalization;
using SolidWorks.Interop.sldworks;
using Math=System.Math;
using File=System.IO.File;
public partial class NeedleAssembly {
 Dimension AnglePitch() {
   Feature mf=(Feature)ad.FeatureByName("CameraPitch90");
   if(mf==null){
     model.ClearSelection2(true);
     Check(Ref("Saddle",0).Select2(false,1)&&Ref("Cradle",2).Select2(true,1),"pitch planes");
     int err; double t=Math.PI/2;
     Mate2 joint=ad.AddMate5(6,0,false,0,0,0,0,0,t,t,t,false,false,0,out err);
     Check(err==1&&joint!=null,"camera pitch mate "+err);
     model.ClearSelection2(true);mf=(Feature)joint;mf.Name="CameraPitch90";
     Check(model.EditRebuild3(),"pitch rebuild");
     Log("Pitch mount "+Fmt(Pose(C["Cradle"])));
   }
   return ((DisplayDimension)mf.GetFirstDisplayDimension()).GetDimension2(0);
 }
 void LocateIntake() {
   Mate2 offset=null;
   foreach(int idx in new int[]{1,2,0}){
     model.ClearSelection2(true);
     Check(Ref("Duct",idx).Select2(false,1)&&Ref("Intake",idx).Select2(true,1),"intake datum");
     int err;
     double t=idx==0?.006:0;
     offset=ad.AddMate5(idx==0?5:0,0,false,t,t,t,0,0,0,0,0,false,false,0,out err);
     Check(err==1&&offset!=null,"intake mate "+idx+" failed "+err);
   }
   model.ClearSelection2(true);
   Feature f=(Feature)offset;f.Name="IntakeDatum";
   Dimension rise=((DisplayDimension)f.GetFirstDisplayDimension()).GetDimension2(0);
   rise.Name="InletAboveBase_mm";
   Check(model.EditRebuild3(),"inlet mate rebuild");
   Log("Intake "+Fmt(Pose(C["Intake"])));
 }
 public void SetTilt(double degrees,string id) {
   var pitch=AnglePitch();
   double value=(90-degrees)*Math.PI/180;
   Check(pitch.SetSystemValue3(value,1,null)==0,"set camera pitch");
   Check(model.EditRebuild3(),"camera tilt rebuild");
   var b=Pose(C["Cradle"]);var v=Pose(C[id]);
   double a=Math.Atan2(b[1],b[0])*180/Math.PI;
   double sight=Math.Atan2(v[7],v[6])*180/Math.PI;
   Log("Tilt input "+degrees+" -> cradle "+a+" camera "+sight);
   Check(Math.Abs(a-degrees)<.01&&Math.Abs(sight-degrees)<.01,"camera tilt mismatch");
 }
 public void SetHeight(double height) {
   Feature f=(Feature)ad.FeatureByName("IntakeDatum");
   Dimension rise=((DisplayDimension)f.GetFirstDisplayDimension()).GetDimension2(0);
   Check(rise.SetSystemValue3((height-3)*.001,1,null)==0,"set inlet height");
   Check(model.EditRebuild3(),"intake height rebuild");
   Check(Math.Abs(Pose(C["Intake"])[10]*1000-height)<.001,"intake height mismatch");
   Check(Math.Abs(Pose(C["Base"])[10]*1000-3)<.001,"base moved unexpectedly");
 }
 public void TiltTest(bool extensive) {
   app.CommandInProgress=true;Bind(assemblyName);
   using(var data=new StreamWriter(V("Adjustment.csv"),false,System.Text.Encoding.UTF8)){
    data.AutoFlush=true;
    data.WriteLine("mode,angle_deg,optical_x_mm,optical_z_mm,cradle_deg,camera_deg,inlet_mm,left_deg,right_deg,interferences,kg,cg_m,cgy_m,cgz_m,ix,iy,iz");
    foreach(string mode in new[]{"CCD_LINE","ANALOG_VIDEO"}){
     SelectCfg(mode);string module=mode=="CCD_LINE"?"LineCCD":"Analog";
     double nose=mode=="CCD_LINE"?11.66:14.2;
     int count=extensive?20:2;
     for(int k=0;k<=count;k++){
       double a=5.0-10.0*k/count;
       SetTilt(a,module);
       foreach(double h in (extensive?new[]{8.5,9.0,10.0}:new[]{k%2==0?8.5:10.0})){
        SetHeight(h);
        if(Math.Abs(Angle("Horn"))>.0001)DriveServo(0);
        int ms=0;
        double[] mass=(double[])model.Extension.GetMassProperties2(2,out ms,false);
        Check(ms==0&&mass.Length>=9,"mass");
        string massRow=string.Join(",",new[]{mass[5],mass[0],-mass[2],mass[1],mass[6],mass[8],mass[7]}.Select(z=>z.ToString("R",CultureInfo.InvariantCulture)));
        double steering=k%3==0?32:k%3==1?-21.003505:0;
        DriveServo(steering);
        string tag=mode+"_adjust_"+k+"_"+(h<9?"low":(h==9?"middle":"high"));
        var b=Pose(C["Cradle"]);var v=Pose(C[module]);
        int n=Interference(tag);
        data.WriteLine(mode+","+Fmt(new[]{a,v[9]*1000+nose*v[6],v[10]*1000+nose*v[7],
         Math.Atan2(b[1],b[0])*180/Math.PI,Math.Atan2(v[7],v[6])*180/Math.PI,
         Pose(C["Intake"])[10]*1000,Angle("FrontL"),Angle("FrontR"),n})+","+massRow);
        if((k==0||k==count)&&h<9)Capture(tag,4);
        Check(n==0,"Interference "+tag);
       }
     }
     DriveServo(0);SetTilt(0,module);SetHeight(9);
    }
   }
   Log("PASS adjustment "+(extensive?"full":"quick"));
 }
}
