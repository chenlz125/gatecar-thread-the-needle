using System;
using System.IO;
using System.Windows.Forms;
using System.Text;
public class ChooseController {
 [STAThread]static int Main(string[] args){
   try{
     Console.OutputEncoding=new UTF8Encoding(false);
     bool keil=args.Length==2 && args[1]=="--keil";
     if((!keil && args.Length!=1)||!Directory.Exists(args[0]))return 2;
     using(var d=new OpenFileDialog {Title=keil?"选择可信的 Keil 5 工程":"选择本机可信的控制器源码",
         Filter=keil?"Keil µVision 工程|*.uvproj;*.uvprojx":"Needle SDK 源码|*.py;*.c;*.cpp",
         Multiselect=false,CheckFileExists=true,RestoreDirectory=true}){
       if(d.ShowDialog()!=DialogResult.OK)return 3;
       string ext=Path.GetExtension(d.FileName).ToLowerInvariant();
       if(keil ? (ext!=".uvproj"&&ext!=".uvprojx") : (ext!=".c"&&ext!=".cpp"&&ext!=".py"))return 2;
       if(new FileInfo(d.FileName).Length>(keil?8388608:1048576))throw new IOException(keil?"工程文件超过 8 MiB":"源码超过 1 MiB");
       string msg=keil?"读取 "+Path.GetFileName(d.FileName)+" 引用的源码和头文件，在临时目录编译，不执行工程的构建脚本。\r\n\r\n点击试跑后，工程代码以你的账户权限在本机运行。只继续导入你信任的工程。":
         "将准备 "+Path.GetFileName(d.FileName)+" 的只读副本。\r\n\r\n控制器在本机以你的账户权限执行，可以读写本地文件。请确认你信任此源码。选择后还需在工作室启动试跑。";
       if(MessageBox.Show(msg,"本机代码执行确认",MessageBoxButtons.OKCancel,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.OK)return 3;
       if(keil)File.WriteAllText(Path.Combine(args[0],"selection.txt"),d.FileName,new UTF8Encoding(false));
       else File.Copy(d.FileName,Path.Combine(args[0],"controller"+ext),false);
       Console.WriteLine(Path.GetFileName(d.FileName));return 0;
     }
   }catch(Exception e){Console.Error.WriteLine(e.Message);return 2;}
 }
}
