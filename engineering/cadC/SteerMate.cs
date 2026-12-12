using System;
using SolidWorks.Interop.sldworks;
using Math=System.Math;
public partial class NeedleAssembly {
 public Dimension ControlMate(){
   var mf=(Feature)ad.FeatureByName("SteerInput90");
   if(mf==null){
    Log("Degrees of freedom L,H,Tie,Push "+C["KnuckleL"].GetConstrainedStatus()+","+C["Horn"].GetConstrainedStatus()+","+C["Tie"].GetConstrainedStatus()+","+C["Push"].GetConstrainedStatus());
    model.ClearSelection2(true);
    var p=Ref("FrontBridge",1);
    var q=Ref("Horn",2);
    Check(p.Select2(false,1)&&q.Select2(true,1),"Horn datum");
    int e;
    double a=Math.PI/2;
    Mate2 angle=ad.AddMate5(6,0,false,0,0,0,0,0,a,a,a,false,false,0,out e);
    Check(e==1&&angle!=null,"Steering angle mate "+e);
    model.ClearSelection2(true);
    mf=(Feature)angle;mf.Name="SteerInput90";
    Check(model.EditRebuild3(),"Steering angle rebuild");
   }
   Dimension dim=((DisplayDimension)mf.GetFirstDisplayDimension()).GetDimension2(0);
   Check(dim!=null,"steer dimension");
   return dim;
 }
 public void DriveServo(double pos){
   var dim=ControlMate();
   double value=(90.0-pos)*Math.PI/180;
   int code=dim.SetSystemValue3(value,1,null);
   Check(code==0,"set steering angle error "+code);
   Check(model.EditRebuild3(),"actuated rebuild");
   double actual=Angle("Horn");
   Log("Input "+pos+" drive angle "+dim.SystemValue*180/Math.PI+" actual "+actual);
   Check(Math.Abs(actual-pos)<.015,"Steering mismatch "+actual);
 }
}
