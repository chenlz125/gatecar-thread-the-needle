using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Collections.Generic;
using System.Diagnostics;
using System.Security.Cryptography;
using SolidWorks.Interop.sldworks;
using File=System.IO.File;
using Path=System.IO.Path;
class Audit: SwKit {
 public Audit(string dir):base(dir){}
 static string Hash(string path){
   using(var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
   using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(f)).Replace("-","");
 }
 void Verify(string name,string output,string config,bool missing=false) {
  string path=P(name),outFile=P(output+".glb");
  string hash=Hash(path);
  var ps=new ProcessStartInfo(System.Environment.GetEnvironmentVariable("NEEDLE_SW_HELPER")??Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,@"..\plugin\runtime\NeedleSw.exe")),
    "\""+path+"\" \""+outFile+"\" \""+config+"\""){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
  using(var p=Process.Start(ps)){
   if(!p.WaitForExit(180000)){p.Kill();throw new TimeoutException("Bridge timed out");}
   string s=p.StandardOutput.ReadToEnd()+p.StandardError.ReadToEnd();
   Log(output+" "+p.ExitCode+" "+s.Trim());
   if(missing){Check(p.ExitCode==2&&!File.Exists(outFile)&&s.Contains("INTENTIONALLY_MISSING"),"missing reference diagnostic");}
   else Check(p.ExitCode==0&&File.Exists(outFile),"failed import");
  }
  Check(hash==Hash(path),"Modified CAD source");
  Log(name+" unchanged SHA-256 "+hash);
 }
 public void Test(){
   string original=P("NeedleMini.SLDASM");
   string held=P("IndependentOpenReference.SLDPRT");
   if(!File.Exists(held))File.Copy(P("NM_Reflectance.SLDPRT"),held);
   var user=Open(held,1);
   string title=user.GetTitle();
   int n=app.GetDocumentCount();
   Action verify=delegate{
    Check(app.GetDocumentCount()==n&&user.GetTitle()==title&&app.GetOpenDocumentByName(held)!=null,"original document closed");
    Log("PASS original document still open: "+title);
   };
   Verify("NM_Wheel.SLDPRT","part","");verify();
   Verify("NeedleMini.SLDASM","nativeCCD","CCD_LINE");verify();
   Verify("NeedleMini.SLDASM","nativePAL","ANALOG_VIDEO");verify();
   // A private disposable copy with a deliberately unresolved reference.
   string broken=P("Broken.SLDASM"); File.Copy(original,broken);
   string fake=P("INTENTIONALLY_MISSING.SLDPRT");
   File.Copy(P("NM_Wheel.SLDPRT"),fake);
   string[] deps=(string[])app.GetDocumentDependencies2(broken,true,false,false);
   string src=deps.First(nm=>nm.EndsWith("NM_Wheel.SLDPRT",StringComparison.OrdinalIgnoreCase)&&nm.Contains("\\"));
   bool success=app.ReplaceReferencedDocument(broken,src,fake);
   Log("Replaced fixture reference "+success);
   Check(success,"broken case");
   string root=Path.GetFullPath(dest)+Path.DirectorySeparatorChar;
   string backup=P("fixture-spare.SLDPRT");
   Check(Path.GetFullPath(fake).StartsWith(root)&&Path.GetFullPath(backup).StartsWith(root)&&!File.Exists(backup),"path");
   File.Move(fake,backup);
   Verify("Broken.SLDASM","rejected","CCD_LINE",true);verify();
   Log("PASS read-only native conversions");
 }
 [STAThread]static int Main(string[] args){
  try{
    string here=AppDomain.CurrentDomain.BaseDirectory;
    string dest=Path.GetFullPath(Path.Combine(here,@"..\testout\import_"+DateTime.Now.ToString("yyyyMMdd_HHmmss")));
    Directory.CreateDirectory(dest);
    foreach(string src in Directory.GetFiles(Path.Combine(here,@"..\release\SWC"),"*.SLD*"))File.Copy(src,Path.Combine(dest,Path.GetFileName(src)));
    Log(Path.GetFileName(dest));
    using(var k=new Audit(dest))k.Test();
    return 0;
  }catch(Exception e){Console.Error.WriteLine(e);return 2;}
 }
}
