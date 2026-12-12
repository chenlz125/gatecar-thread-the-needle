using System;
using System.Runtime.InteropServices;
using SolidWorks.Interop.sldworks;
class Finish{
 [STAThread]static int Main(string[] args){
  SldWorks sw;
  try{sw=(SldWorks)Marshal.GetActiveObject("SldWorks.Application");}
  catch(COMException){Console.WriteLine("No active instance");return 0;}
  int pid=sw.GetProcessID();
  int n=sw.GetDocumentCount();
  Console.WriteLine("CAD process "+pid+" documents "+n);
  if(pid!=Int32.Parse(args[0])||n!=0||sw.ActiveDoc!=null||sw.CommandInProgress){Console.WriteLine("State changed; leave untouched");return 0;}
  sw.ExitApp();Console.WriteLine("Released the empty build instance");return 0;
 }
}
