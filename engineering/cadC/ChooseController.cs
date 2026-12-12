using System;
using System.IO;
using System.Windows.Forms;
using System.Text;
public class ChooseController {
 [STAThread]static int Main(string[] args){
   try{
     Console.OutputEncoding=new UTF8Encoding(false);
     if(args.Length!=1||!Directory.Exists(args[0]))return 2;
     using(var d=new OpenFileDialog {Title="选择本机可信的控制器源码",Filter="Needle SDK 源码|*.py;*.c;*.cpp",Multiselect=false,CheckFileExists=true,RestoreDirectory=true}){
       if(d.ShowDialog()!=DialogResult.OK)return 3;
       string ext=Path.GetExtension(d.FileName).ToLowerInvariant();
       if(ext!=".c"&&ext!=".cpp"&&ext!=".py")return 2;
       if(new FileInfo(d.FileName).Length>1048576)throw new IOException("源码超过 1 MiB");
       string msg="将准备 "+Path.GetFileName(d.FileName)+" 的只读副本。\r\n\r\n控制器在本机以你的账户权限执行，可以读写本地文件。请确认你信任此源码。选择后还需在工作室启动试跑。";
       if(MessageBox.Show(msg,"本机代码执行确认",MessageBoxButtons.OKCancel,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.OK)return 3;
       File.Copy(d.FileName,Path.Combine(args[0],"controller"+ext),false);
       Console.WriteLine(Path.GetFileName(d.FileName));return 0;
     }
   }catch(Exception e){Console.Error.WriteLine(e.Message);return 2;}
 }
}
