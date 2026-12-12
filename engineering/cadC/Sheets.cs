using System;
using System.IO;
using System.Text;
using System.Linq;
using System.Globalization;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;
using Path=System.IO.Path;
using File=System.IO.File;
using Math=System.Math;
using SWView=SolidWorks.Interop.sldworks.View;
class Sheets:SwKit{
 DrawingDoc sheet;
 ModelDoc2 drawing;
 ModelDoc2 assembly;
 string[] views;
 string config;
 public Sheets(string dir):base(dir){}
 public void Validate(){
  foreach(string key in new[]{"CCD","PAL"}){
   string configName=key=="CCD"?"CCD_LINE":"ANALOG_VIDEO";
   var dr=Open(P("NeedleMini_"+key+".SLDDRW"),3);
   Check(dr.ForceRebuild3(false),"drawing rebuild "+key);
   int n=0;
   for(SWView v=((DrawingDoc)dr).IGetFirstView().IGetNextView();v!=null;v=v.IGetNextView()){
    Check(v.ReferencedDocument!=null,"Dangling view");
    Check(v.ReferencedConfiguration==configName,"wrong config "+v.ReferencedConfiguration);
    Check(String.Equals(Path.GetFullPath(v.ReferencedDocument.GetPathName()),P("NeedleMini.SLDASM"),StringComparison.OrdinalIgnoreCase),"drawing external dependency "+v.ReferencedDocument.GetPathName());
    n++;
   }
   Log("Drawing "+configName+" resolved "+n+" local views; force rebuild OK");
   Check(n==4,"incomplete drawing");Close(dr);
  }
 }
 public void OpenParent(){
   assembly=Open(P("NeedleMini.SLDASM"),2);
   views=(string[])assembly.GetModelViewNames();
 }
 void Note(double x,double y,string text,double height=3,bool bold=false) {
   drawing.ClearSelection2(true);
   var n=(Note)drawing.InsertNote(text);Check(n!=null,"Text "+text);
   Annotation a=(Annotation)n.GetAnnotation();var fmt=(TextFormat)a.GetTextFormat(0);
   fmt.TypeFaceName="宋体";fmt.CharHeight=height*.001;fmt.Bold=bold;
   a.SetTextFormat(0,false,fmt);
   Check(a.SetPosition2(x*.001,y*.001,0),"note at "+x);
   drawing.ClearSelection2(true);
 }
 void Rule(double x1,double y1,double x2,double y2) {
   object line=drawing.SketchManager.CreateLine(x1*.001,y1*.001,0,x2*.001,y2*.001,0);
   Check(line!=null,"line");
 }
 void Rect(double x1,double y1,double x2,double y2){
   Rule(x1,y1,x2,y1);Rule(x2,y1,x2,y2);Rule(x2,y2,x1,y2);Rule(x1,y2,x1,y1);
 }
 void H(double x1,double x2,double y,double outside,string label){
   Rule(x1,y+3,x1,outside);Rule(x2,y+3,x2,outside);Rule(x1,y,x2,y);
   Rule(x1,y,x1+3,y+1);Rule(x1,y,x1+3,y-1);Rule(x2,y,x2-3,y+1);Rule(x2,y,x2-3,y-1);
   Note((x1+x2)*.5-label.Length*.95,y+6,label,2.7);
 }
 void AddView(int index,double x,double y,double scale,bool shaded){
   SWView v=sheet.CreateDrawViewFromModelView3(assembly.GetPathName(),views[index],x*.001,y*.001,0);
   Check(v!=null,"Create "+views[index]);
   v.ReferencedConfiguration=config;
   v.UseSheetScale=0;v.ScaleDecimal=scale;
   v.Position=new double[]{x*.001,y*.001};
   v.SetDisplayMode3(false,2,false,true);
   v.SetDisplayTangentEdges2(2);
   Check(v.ReferencedConfiguration==config,"View config "+views[index]);
   Log(views[index]+" scale "+v.ScaleDecimal+" xyxy "+Fmt((double[])v.GetOutline()));
 }
 public void Draw(string cfg,string stem,bool trial=false) {
   config=cfg;
   string target=P(stem+".SLDDRW");
   Check(!File.Exists(target),"drawing exists");
   bool line=config=="CCD_LINE";
   if(assembly.ConfigurationManager.ActiveConfiguration.Name!=cfg)Check(assembly.ShowConfiguration2(cfg),"switch");
   drawing=New(3);
   sheet=(DrawingDoc)drawing;
   Check(sheet.SetupSheet6("NM / C".Replace(" / ","-"),8,13,1,1,false,"",.420,.297,"",true,0,0,0,0,0,0),"setup drawing");
   sheet.EditSheet();
   Sheet s=(Sheet)sheet.GetCurrentSheet();
   double w=0,h=0;s.GetSize(ref w,ref h);Log("Sheet size "+w+" "+h);
   AddView(5,94,194,1,false);
   AddView(1,94,70,1,false);
   AddView(4,236,70,1,false);
   AddView(7,252,199,.76,true);
   sheet.ActivateView("");
   Log("Sheet before "+Fmt((double[])s.GetProperties2()));
   s.SetScale(1,1,false,false);sheet.ActivateView("");
   Log("Sheet after "+Fmt((double[])s.GetProperties2()));
   var sk=drawing.SketchManager;sk.AddToDB=true;
   try{
     Rect(7,7,413,290);Rule(7,269,413,269);Rule(7,19,413,19);Rule(321,19,321,269);
     Rule(7,128,321,128);Rule(167,19,167,128);Rule(179,128,179,269);
     Rule(321,176,413,176);Rule(321,94,413,94);Rule(321,53,413,53);
     H(26.05,161.95,259,252,"135.9");
     H(46.05,134.05,23,31,"88");
     H(185,287,23,31,"102");
   }finally{sk.AddToDB=false;}
   drawing.ClearSelection2(true);
   Note(12,285,"NEEDLE MINI     /     微型阿克曼底盘总装",4.8,true);
   Note(191,284,line?"01    /    CCD 线阵配置":"02    /    模拟视频配置",4.2,true);
   Note(327,284,"NM-01    /    REV C",4,true);
   Note(12,136,"01     俯视     /     PLAN",2.7,true);
   Note(184,136,"02     等轴测     /     ISO     0.76 : 1",2.7,true);
   Note(12,124,"03     侧视     /     SIDE",2.7,true);
   Note(172,124,"04     前视     /     FRONT",2.7,true);
   Note(327,263,"基准尺寸    /    mm",3.2,true);
   string[] fields={"长度","直行宽度","配置高度","轮胎外径 × 胎宽","轴距 / 轮距","主销间距","吸口标称间隙"};
   string[] vals={"135.9","114.0",line?"76.0":"80.0","32 × 12","88 / 102","84.0","9.0"};
   for(int j=0;j<fields.Length;j++){Note(327,251-j*10.6,fields[j],2.7);Note(381,251-j*10.6,vals[j],2.7,true);}
   Note(327,170,"动力与感知",3.2,true);
   string[] items={line?"CCD_LINE   /   有效 1500 像元":"ANALOG_VIDEO   /   PAL 625 / 50",
     line?"2 MHz 驱动     1 MHz 采样":"27 MHz 接收     25 帧每秒","车端采集时钟上限 30 MHz",
     "正交线圈 × 3     光电 × 6","多区 ToF     六轴 IMU",
     "超声 × 2     后轮编码器 × 2","机械转向      双后轮驱动"};
   for(int j=0;j<items.Length;j++)Note(327,158-j*9.15,items[j],2.65);
   Note(327,88,"使用说明",3.2,true);
   Note(327,77,"内轮最大转角 32°，外轮约 21°",2.6);
   Note(327,69,"相机俯仰 ±5°，吸口 8.5 至 10 mm",2.6);
   Note(327,61,"车载器件为等效结构，未作实物认证",2.6);
   Note(327,47,"估算质量    /    "+(line?"263.58 g":"266.33 g"),3.1,true);
   Note(327,36,"图号    NM-C-"+(line?"CCD":"PAL")+"    总装参考",2.7);
   Note(327,27,"SOLIDWORKS 2026     A3     1 : 1",2.65);
   Note(12,15,"穿针引线场地工作室     /     NeedleMini.SLDASM        /        参考尺寸对应中位，额定转角须检查整车扫掠。",2.5);
   Note(356,15,"2026.12     /     "+(line?"01":"02")+"    OF    02",2.5);
   drawing.ClearSelection2(true);Check(drawing.EditRebuild3(),"drawing rebuild");
   drawing.ViewZoomtofit2();drawing.GraphicsRedraw2();
   Save(drawing,target);
   Check(drawing.SaveBMP(P(stem+".bmp"),1754,1240),"drawing preview");
   app.CommandInProgress=false;
   var pdf=(ExportPdfData)app.GetExportFileData(1);pdf.ViewPdfAfterSaving=false;
   pdf.SetSheets(1,null);
   int e=0,warn=0;bool ok=drawing.Extension.SaveAs3(P(stem+".pdf"),0,1,pdf,null,ref e,ref warn);
   Log("PDF "+ok+" err="+e+" warn="+warn);Check(ok,"PDF export");
   Close(drawing);
 }
 public void Pack(string folder){
  var pack=assembly.Extension.GetPackAndGo();
  pack.IncludeDrawings=true;pack.IncludeSimulationResults=false;pack.IncludeToolboxComponents=false;
  pack.IncludeSuppressed=true;pack.FlattenToSingleFolder=true;
  Directory.CreateDirectory(folder);
  object list;
  Check(pack.GetDocumentNames(out list),"collect parts");
  var files=(string[])list;
  Log("Pack references "+files.Length);
  foreach(string name in files){
   Check(Path.GetFullPath(name).StartsWith(dest+"\\",StringComparison.OrdinalIgnoreCase),"off-project "+name);
   Check(!Path.GetFileName(name).StartsWith("Trial"),"Unreleased drawing in folder");
  }
  Check(pack.SetSaveToName(true,Path.GetFullPath(folder)),"pack target");
  var status=(int[])assembly.Extension.SavePackAndGo(pack);
  Log("pack "+string.Join(",",status));
  Check(status.All(n=>n==0),"pack failure");
 }
 [STAThread]static int Main(string[] args){
  try{
   string cwd=AppDomain.CurrentDomain.BaseDirectory;
   using(var k=new Sheets(args[0]=="verify"?args[1]:Path.Combine(cwd,"model"))){
     k.app.CommandInProgress=true;if(args[0]=="verify"){k.Validate();return 0;}k.OpenParent();
     if(args[0]=="pack")k.Pack(Path.GetFullPath(args[1]));
     else k.Draw(args[0],args[1]);
   }
   return 0;
  }catch(Exception e){Console.Error.WriteLine(e);return 2;}
 }
}
