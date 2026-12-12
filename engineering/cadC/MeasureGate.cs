// Read-only dimensional audit of the 22nd reference kit, outside distributable product data.
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Linq;
using System.Collections.Generic;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
class MeasureGate {
 static void Require(bool v,string reason){if(!v)throw new InvalidOperationException(reason);}
 [STAThread] static int Main(){
   Console.OutputEncoding=new UTF8Encoding(false);
   try{Run();return 0;}catch(Exception ex){Console.Error.WriteLine(ex.Message);return 1;}
 }
 static void Run(){
   var src=Path.GetFullPath("work/testout/gate-ref/电磁导航门 装配体.SLDASM");
   var dst=Path.GetFullPath("work/testout/gate-ref/gate.glb");
   Require(File.Exists(src)&&!File.Exists(dst),"missing assembly or existing destination");
   string sha;
   using(var h=SHA256.Create())sha=BitConverter.ToString(h.ComputeHash(File.ReadAllBytes(src))).Replace("-","").ToLowerInvariant();
   Require(sha=="478f6d6f117e7dca0962830049dbe57d198f0afd202a0ead32ba61f5cdc32473","unexpected reference");
   var existing=Process.GetProcessesByName("SLDWORKS").Select(p=>p.Id).ToList();
   SldWorks sw=null; bool created=false;
   try{sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application");}
   catch(COMException err){
     if(err.ErrorCode!=unchecked((int)0x800401e3)||existing.Count!=0)throw;
     sw=(SldWorks)Activator.CreateInstance(Type.GetTypeFromProgID("SldWorks.Application.34"));created=true;
   }
   Console.WriteLine("Owned by measurement="+created+", prior documents="+sw.GetDocumentCount());
   Require(sw.ActiveDoc==null&&sw.GetDocumentCount()==0,"Active documents. Skip native read.");
   string own=null;
   try{
     int errors=0,warnings=0;
     var doc=sw.OpenDoc6(src,2,3,"",ref errors,ref warnings);
     Require(doc!=null&&doc.GetPathName()==src,"reference was not opened");
     own=doc.GetTitle();
     Require(doc.IsOpenedReadOnly()&&errors==0,"read-only open failed "+errors);
     ((AssemblyDoc)doc).ResolveAllLightWeightComponents(false);
     var glb=new Glb();
     glb.Assembly(doc);
     Require(!glb.missing.Any(),"unresolved components");
     var metadata=new{source=sha,file=Path.GetFileName(src),readOnly="native read-only",sw=sw.RevisionNumber(),swWarning=warnings,occurrences=glb.instances};
     Console.WriteLine("reference measurements "+glb.instances.Count+" components, "+glb.triangles+" triangles, SW warnings "+warnings);
     glb.Save(dst,metadata);
   } finally {
     if(own!=null)sw.CloseDoc(own);
     if(created&&sw.GetDocumentCount()==0){sw.ExitApp();Console.WriteLine("closed isolated measurement instance");}
   }
 }
}
