using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

internal static class Program {
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [STAThread] static int Main(string[] args){
        SetProcessDPIAware();Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        bool silent=Array.Exists(args,x=>Array.IndexOf(new[]{"/s","-s","--silent"},x.ToLowerInvariant())>=0);
        try{
#if UNINSTALL
            var dir=AppDomain.CurrentDomain.BaseDirectory;
            if(!silent&&MessageBox.Show("卸载此目录中的 Prism 10 组件和快捷方式？\n\n"+dir+"\n\n照片、个人设置、编辑记录和经典版不受影响。","Prism 10 · 卸载",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return 0;
            Engine.Remove(dir,true);
#else
            var o=new Options();bool studio=false,stage=false,noDesk=false,noStart=false;
            foreach(var a in args){
                switch(a.ToLowerInvariant()){
                    case "/s":case "--silent":case "-s":break;
                    case "/studio":studio=true;break;
                    case "/bigscreen":stage=true;break;
                    case "/portable":case "--portable":o.Portable=true;break;
                    case "/nodesktop":noDesk=true;break;
                    case "/nostartmenu":noStart=true;break;
                    default:if(a.StartsWith("/Dir=",StringComparison.OrdinalIgnoreCase)&&a.Length>5)o.Destination=a.Substring(5);else throw new ArgumentException("无法识别的参数："+a);break;
                }
            }
            o.Studio=studio||!stage;o.BigScreen=stage||!studio;
            o.StartMenu=!o.Portable&&!noStart;o.Desktop=!o.Portable&&!noDesk;
            if(o.Destination==null)o.Destination=Engine.DefaultDir(o.Portable);
            if(silent)Engine.Install(o,delegate(int n,string s){});
            else Application.Run(new Wizard(o));
#endif
            return 0;
        }catch(Exception e){
            if(!silent)MessageBox.Show(e.Message+"\n请检查目录权限，并关闭正在运行的 Prism 10 后再试。","Prism 10",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
