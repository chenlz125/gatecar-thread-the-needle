using System;
using Needle;
// Interoperability harness only. This world does not implement rigid-body contacts.
class LocalChannel {
 static int Main(){
  using(var ch=Channel.Start(()=>new FreeSpace(), Environment.GetCommandLineArgs())){
   while(ch.Update())System.Threading.Thread.Sleep(1);
   Console.WriteLine(ch.error);return String.IsNullOrEmpty(ch.error)?0:1;
  }
 }
}
