// Native read-only bridge. Only the Windows file picker may supply a user's CAD path from the studio.
// Command-line conversion also supports a non-interactive build / audit invocation by the file owner.
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Linq;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Windows.Forms;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
using Environment=System.Environment;
class NeedleSw {
 static void Ensure(bool ok,string reason){if(!ok)throw new InvalidOperationException(reason);}
 static string Hash(string path){
   using(var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
   using(var sha=SHA256.Create())return BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant();
 }
 static void ConvertModel(string path,string config,string output,string alias) {
   path=Path.GetFullPath(path);
   Ensure(File.Exists(path),"文件不存在");
   string ext=Path.GetExtension(path).ToLowerInvariant();
   int type=ext==".sldasm"?2:ext==".sldprt"?1:0;
   Ensure(type>0,"请选择 .SLDASM 或 .SLDPRT");
   Ensure(!File.Exists(output)&&!File.Exists(output+".json"),"输出文件已存在");
   string fingerprint=Hash(path);
   SldWorks sw=null;ModelDoc2 model=null;
   bool owns=false,opened=false,priorProgress=false,tookProgress=false;
   string prev=null,ownTitle=null;
   var original=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
   try{
     try{sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application");}
     catch(COMException e){
       if(e.ErrorCode!=unchecked((int)0x800401E3))throw;
       Ensure(Process.GetProcessesByName("SLDWORKS").Length==0,"SOLIDWORKS 正在启动或忙碌，请稍后重试");
       Type t=Type.GetTypeFromProgID("SldWorks.Application");
       Ensure(t!=null,"读取原生文件需要本机可用的 SOLIDWORKS。离线也可导入 GLB 或车模包。");
       sw=(SldWorks)Activator.CreateInstance(t);owns=true;
     }
     var active=sw.ActiveDoc as ModelDoc2;
     if(active!=null)prev=active.GetTitle();
     foreach(ModelDoc2 doc in (object[])sw.GetDocuments()??new object[0]){
       original.Add(doc.GetTitle());
       string other=doc.GetPathName();
       if(string.Equals(Path.GetFileName(other),Path.GetFileName(path),StringComparison.OrdinalIgnoreCase)){
         Ensure(string.Equals(other,path,StringComparison.OrdinalIgnoreCase),"同名零件或装配已在别处打开，请先关闭重名文档");
         Ensure(!doc.GetSaveFlag(),"当前文件有未保存的更改。请先另存副本，原文档保持打开。");
         model=doc;
       }
     }
     int err=0,warn=0;
     if(model==null){
       model=sw.OpenDoc6(path,type,3,config,ref err,ref warn);
       if(model!=null){
         ownTitle=model.GetTitle();
         opened=!original.Contains(ownTitle)&&string.Equals(model.GetPathName(),path,StringComparison.OrdinalIgnoreCase);
         Ensure(opened,"无法确认只读副本，已停止");
         Ensure(model.IsOpenedReadOnly(),"没有获得只读访问");
       }
     }
     Ensure(model!=null,"无法打开所选文件，错误码 "+err);
     if(opened){ priorProgress=sw.CommandInProgress;sw.CommandInProgress=true;tookProgress=true; }
     var glb=new Glb();
     if(alias!=null){
       glb.map=Glb.js.Deserialize<Dictionary<string,string>>(File.ReadAllText(alias)).ToDictionary(k=>k.Value,k=>k.Key);
       glb.trace=Console.WriteLine;
     }
     string[] configs=(string[])model.GetConfigurationNames();
     if(!string.IsNullOrEmpty(config)&&model.ConfigurationManager.ActiveConfiguration.Name!=config){
       Ensure(configs.Contains(config),"没有配置 "+config+"。可用配置 "+string.Join(", ",configs));
       Ensure(opened,"请先在已打开文档中切换到 "+config+"。助手不会切换用户文档。");
       Ensure(model.ShowConfiguration2(config),"无法读取配置 "+config);
     }
     config=model.ConfigurationManager.ActiveConfiguration.Name;
     if(type==2){
       string[] refs=(string[])model.GetDependencies2(true,true,false)??new string[0];
       for(int i=1;i<refs.Length;i+=2){
         string file=refs[i]??"";
         if(file.StartsWith("virtual",StringComparison.OrdinalIgnoreCase))continue;
         if(!File.Exists(file)&&!File.Exists(Path.Combine(Path.GetDirectoryName(path),Path.GetFileName(file))))
           glb.missing.Add(Path.GetFileName(refs[i-1])+" ("+Path.GetFileName(file)+")");
       }
       Ensure(glb.missing.Count==0,"缺失引用 "+string.Join("、",glb.missing.Distinct().Take(50)));
       if(opened)((AssemblyDoc)model).ResolveAllLightWeightComponents(false);
       glb.Assembly(model);
     }else glb.Part(model);
     Ensure(err==0,"文件报告错误，请在 SOLIDWORKS 中核实依赖。错误码 "+err);
     int status=-1;double[] mass=null;
     if(opened){
       model.ClearSelection2(true);
       mass=(double[])model.Extension.GetMassProperties2(2,out status,false);
     }
     if(status!=0||mass==null||mass.Length<12||mass[5]<=0)mass=null;
     var meta=new{schema=1,kind=type==1?"part":"assembly",file=Path.GetFileName(path),source=fingerprint,
      sw=sw.RevisionNumber(),configuration=config,configurations=configs,units="m",massSI=mass,
      massStatus=status,swWarning=warn,readOnly=opened?"native read-only":"existing document (no edits)",
      suppressed=glb.suppressed,triangles=glb.triangles,occurrences=glb.instances};
     Ensure(Hash(path)==fingerprint,"读取中源文档发生变更，未输出");
     glb.Save(output,meta);
     File.WriteAllText(output+".json",Glb.js.Serialize(meta),new UTF8Encoding(false));
     Console.WriteLine(config+" "+glb.instances.Count+" occurrences, "+glb.triangles+" triangles, "+new FileInfo(output).Length+" bytes. SHA256 "+Hash(output));
   }finally{
     if(sw!=null){
       if(tookProgress)sw.CommandInProgress=priorProgress;
       if(opened&&ownTitle!=null&&!original.Contains(ownTitle))sw.CloseDoc(ownTitle);
       if(!string.IsNullOrEmpty(prev)&&opened){int e=0;sw.ActivateDoc3(prev,false,2,ref e);}
       if(owns&&sw.GetDocumentCount()==0)sw.ExitApp();
     }
   }
 }
 [STAThread]static int Main(string[] args){
   try{
    Console.OutputEncoding=new UTF8Encoding(false);
    System.Threading.Thread.CurrentThread.CurrentCulture=System.Globalization.CultureInfo.InvariantCulture;
    Ensure(args.Length>=2,"Usage: NeedleSw.exe --pick|source.SLDASM output.glb [configuration] [build-alias.json]");
    string path=args[0];
    if(path=="--pick"){
      using(var dialog=new OpenFileDialog{Title="只读导入车模  ·  仅选择可信的本地装配或零件",Filter="SOLIDWORKS 装配与零件|*.sldasm;*.sldprt",Multiselect=false,CheckFileExists=true,RestoreDirectory=true}){
       if(dialog.ShowDialog()!=DialogResult.OK)return 3;
       path=dialog.FileName;
      }
    }
    ConvertModel(path,args.Length>2?args[2]:"",Path.GetFullPath(args[1]),args.Length>3?args[3]:null);
    return 0;
   }catch(Exception e){Console.Error.WriteLine(e.Message);return 2;}
 }
}
