using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly:AssemblyVersion("10.0.1.0")]
[assembly:AssemblyFileVersion("10.0.1.0")]
[assembly:AssemblyProduct("Prism 10")]
[assembly:AssemblyCompany("Prism")]
[assembly:AssemblyTitle("Prism 10.0.1 Setup")]

internal sealed class Options {
    public bool Studio=true, BigScreen=true, Portable=false, StartMenu=true, Desktop=true;
    public string Destination;
}

internal static class Engine {
    internal const string Version="10.0.1";
    const string Programs=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\Prism10.Suite";
    const string Apps=@"Software\RegisteredApplications";
    const string Classes=@"Software\Classes\";
    const string Marker=".prism10-install";
    const string Uninstaller="Uninstall-Prism10.exe";
    static readonly string[] Products={"Studio","BigScreen"};
    static readonly RegistryKey RegistryRoot=Registry.CurrentUser;
    static readonly string Prefix="";
#if TEST
    // Only the separately built acceptance harness uses these isolated paths.
    internal static readonly string TestId="PrismTest"+Guid.NewGuid().ToString("N");
    internal static string Sandbox;
    static Engine(){ Prefix=@"Software\"+TestId+@"\"; }
#endif
    static string Id(string p){return "Prism10."+p;}
    static string Title(string p){return "Prism 10 "+p;}
    static string App(string p){return "Prism10-"+p+".exe";}
    static string Exe(string dir,string p){return Path.Combine(dir,App(p));}
    static string Quote(string s){return "\""+s+"\"";}
    static bool Same(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static string Read(string key,string name){using(var k=RegistryRoot.OpenSubKey(Prefix+key))return k==null?null:k.GetValue(name) as string;}
    static string Location(){return Read(Programs,"InstallLocation");}
    public static string DefaultDir(bool portable){
        if(portable)return Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"Prism10-Portable");
        return Location()??Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","Prism10");
    }
    public static string Link(string p,bool desktop,bool portable){
#if TEST
        var folder=Path.Combine(Sandbox,desktop?"Desktop":"Start");
#else
        var folder=Environment.GetFolderPath(desktop?Environment.SpecialFolder.DesktopDirectory:Environment.SpecialFolder.Programs);
#endif
        if(String.IsNullOrEmpty(folder))throw new IOException("无法定位桌面或开始菜单。");
        return Path.Combine(folder,Title(p)+(portable?" Portable":"")+".lnk");
    }
    public static void Launch(Options o,string p){Process.Start(new ProcessStartInfo(Exe(o.Destination,p)){WorkingDirectory=o.Destination,UseShellExecute=false});}
    public static void OpenDefaults(string p){
        try{Process.Start("ms-settings:defaultapps?registeredAppUser="+Uri.EscapeDataString(Title(p)));}
        catch{Process.Start("ms-settings:defaultapps");}
    }
    [DllImport("shell32.dll")] static extern void SHChangeNotify(int e,uint f,IntPtr a,IntPtr b);
    static void Refresh(){
#if !TEST
        SHChangeNotify(0x08000000,0,IntPtr.Zero,IntPtr.Zero);
#endif
    }
    static void Set(string path,string name,object data,List<Action> undo){
        using(var key=RegistryRoot.CreateSubKey(Prefix+path)){
            object previous=key.GetValue(name);
            var kind=previous==null?RegistryValueKind.String:key.GetValueKind(name);
            undo.Add(delegate{using(var k=RegistryRoot.CreateSubKey(Prefix+path)){
                if(previous==null)k.DeleteValue(name,false);else k.SetValue(name,previous,kind);
            }});
            if(data is byte[])key.SetValue(name,data,RegistryValueKind.None);else key.SetValue(name,data);
        }
    }
    static void Register(string dir,string product,List<Action> undo){
        var name=Title(product);var id=Id(product)+".Image";var exe=Exe(dir,product);
        var cap=@"Software\Prism10\"+product+@"\Capabilities";
        var app=Classes+@"Applications\"+App(product);
        var cmd=Quote(exe)+" \"%1\"";var icon=Quote(exe)+",0";
        Set(app,"FriendlyAppName",name,undo);
        Set(app+@"\shell\open\command","",cmd,undo);
        Set(Classes+id,"",name,undo);Set(Classes+id+@"\DefaultIcon","",icon,undo);
        Set(Classes+id+@"\shell\open\command","",cmd,undo);
        Set(cap,"ApplicationName",name,undo);Set(cap,"ApplicationIcon",icon,undo);
        Set(cap,"ApplicationDescription",name+" · 图片与相机 RAW",undo);
        foreach(var ext in Payload.Extensions){
            Set(app+@"\SupportedTypes",ext,"",undo);
            Set(cap+@"\FileAssociations",ext,id,undo);
            Set(Classes+ext+@"\OpenWithProgids",id,new byte[0],undo);
        }
        Set(Apps,name,cap,undo);
    }
    static void RegisterSuite(string dir,string first,List<Action> undo){
        Set(Programs,"InstallLocation",dir,undo);Set(Programs,"DisplayName","Prism 10",undo);
        Set(Programs,"DisplayVersion",Version,undo);Set(Programs,"Publisher","Prism",undo);
        Set(Programs,"DisplayIcon",Quote(Exe(dir,first))+",0",undo);
        Set(Programs,"UninstallString",Quote(Path.Combine(dir,Uninstaller)),undo);
        Set(Programs,"QuietUninstallString",Quote(Path.Combine(dir,Uninstaller))+" /S",undo);
        Set(Programs,"NoRepair",1,undo);Set(Programs,"NoModify",1,undo);
    }
    static void Drop(string path){RegistryRoot.DeleteSubKeyTree(Prefix+path,false);}
    static void DeleteValue(string path,string value){using(var k=RegistryRoot.OpenSubKey(Prefix+path,true))if(k!=null)k.DeleteValue(value,false);}
    static void Unregister(string dir,string p){
        var id=Id(p)+".Image";var app=Classes+@"Applications\"+App(p);
        var cap=@"Software\Prism10\"+p+@"\Capabilities";
        var cmd=Quote(Exe(dir,p))+" \"%1\"";
        if(Same(Read(app+@"\shell\open\command",""),cmd))Drop(app);
        if(Same(Read(Classes+id+@"\shell\open\command",""),cmd)){
            foreach(string ext in Payload.Extensions)DeleteValue(Classes+ext+@"\OpenWithProgids",id);
            Drop(Classes+id);
        }
        if(Same(Read(cap,"ApplicationIcon"),Quote(Exe(dir,p))+",0")){
            if(Same(Read(Apps,Title(p)),cap))DeleteValue(Apps,Title(p));
            Drop(cap);
        }
    }
    static string Shortcut(string file,string target){
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        try{
            dynamic link=shell.CreateShortcut(file);
            try{
                if(target!=null){link.TargetPath=target;link.WorkingDirectory=Path.GetDirectoryName(target);link.IconLocation=target+",0";link.Save();}
                return (string)link.TargetPath;
            }finally{Marshal.FinalReleaseComObject(link);}
        }finally{Marshal.FinalReleaseComObject(shell);}
    }
    static string Hash(Stream input){using(var h=SHA256.Create())return BitConverter.ToString(h.ComputeHash(input)).Replace("-","").ToLowerInvariant();}
    static string HashFile(string path){using(var f=File.OpenRead(path))return Hash(f);}
    static string Full(string path){
        if(String.IsNullOrWhiteSpace(path)||!Path.IsPathRooted(path))throw new IOException("请选择完整的安装路径。");
        var dir=Path.GetFullPath(path).TrimEnd('\\','/');
        if(dir.Length<4||dir.Length>205||dir.StartsWith(@"\\")||dir.IndexOf('%')>=0||dir.Substring(2).Contains(":"))throw new IOException("请使用较短的本地非根目录路径，避免 % 字符。");
        for(var x=new DirectoryInfo(dir);x!=null;x=x.Parent)if(x.Exists&&(x.Attributes&FileAttributes.ReparsePoint)!=0)throw new IOException("请选择不含目录链接的真实路径。");
        return dir;
    }
    static void Plain(string path){
        if(Directory.Exists(path)||(File.Exists(path)&&(File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0))throw new IOException("存在同名目录或链接："+path);
    }
    static Dictionary<string,string> Owned(string dir,bool portable){
        var dict=new Dictionary<string,string>();string marker=Path.Combine(dir,Marker);Plain(marker);
        if(!File.Exists(marker))return dict;
        string[] lines=File.ReadAllLines(marker);
        if(lines.Length<2||lines[0]!=(portable?"Prism10 portable":"Prism10 installed"))throw new IOException("该目录已被其他安装模式占用，请更换目录。");
        foreach(string line in lines){var part=line.Split('|');if(part.Length==2)dict[part[0]]=part[1];}
        return dict;
    }
    static void CheckFile(string file,Dictionary<string,string> owned){
        Plain(file);if(!File.Exists(file))return;
        string value;if(!owned.TryGetValue(Path.GetFileName(file),out value)||value!=HashFile(file))throw new IOException("不会覆盖未登记或已更改的文件："+file);
        for(int n=0;;n++){
            try{using(File.Open(file,FileMode.Open,FileAccess.ReadWrite,FileShare.None)){}break;}
            catch(IOException){if(n>=12)throw new IOException("请先关闭正在使用的程序或文件："+file);System.Threading.Thread.Sleep(250);}
        }
    }
    static void Place(string input,string file,List<Action> undo,List<string> backups){
        if(File.Exists(file)){
            string bak=file+"."+Guid.NewGuid().ToString("N")+".bak";
            File.Move(file,bak);backups.Add(bak);undo.Add(delegate{File.Move(bak,file);});
        }
        File.Move(input,file);undo.Add(delegate{File.Delete(file);});
    }
    static void WritePayload(string source,string temp,Action<int,string> progress,int n,int total){
        using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream(source)){
            if(input==null)throw new IOException("安装包内缺少 "+source);
            using(var output=new FileStream(temp,FileMode.CreateNew,FileAccess.Write)){
                byte[] buf=new byte[1024*1024];int count;
                while((count=input.Read(buf,0,buf.Length))>0){output.Write(buf,0,count);progress((int)((n+input.Position/(double)input.Length)*88/total),"正在写入 "+source);}
            }
        }
        if(HashFile(temp)!=Payload.Hashes[source])throw new InvalidDataException("安装包校验不通过："+source);
    }
    public static bool RequestClose(Options o,IWin32Window parent){
        var dir=Full(o.Destination);var owned=Owned(dir,o.Portable);
        foreach(string p in Products){
            string exe=Exe(dir,p);string expected;
            if(!(p=="Studio"?o.Studio:o.BigScreen)||!File.Exists(exe)||!owned.TryGetValue(App(p),out expected)||HashFile(exe)!=expected)continue;
            foreach(var proc in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(exe)))using(proc){
                try{
                    if(proc.HasExited||proc.MainWindowHandle==IntPtr.Zero||!Same(proc.MainModule.FileName,exe))continue;
                    if(MessageBox.Show(parent,Title(p)+" 正在使用目标目录。\n请先保存照片和画板，未保存的画板将丢失。\n\n是否请求关闭此窗口后继续？", "Prism 10",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return false;
                    if(!proc.HasExited)proc.CloseMainWindow();
                }catch(InvalidOperationException){}catch(System.ComponentModel.Win32Exception){}
            }
        }
        return true;
    }
    public static void Install(Options o,Action<int,string> progress){
        using(var gate=new System.Threading.Mutex(false,@"Local\Prism10.Suite.Setup")){
            bool active;try{active=gate.WaitOne(0);}catch(System.Threading.AbandonedMutexException){active=true;}
            if(!active)throw new IOException("另一项安装正在进行。");
            try{InstallCore(o,progress);}finally{gate.ReleaseMutex();}
        }
    }
    static void InstallCore(Options o,Action<int,string> progress){
        if(!o.Studio&&!o.BigScreen)throw new IOException("请至少选择一个组件。");
        var dir=Full(o.Destination);o.Destination=dir;
        if(!o.Portable&&Location()!=null&&!Same(Location(),dir))throw new IOException("请先卸载原有 Prism 10，或选择原安装位置。");
        var owned=Owned(dir,o.Portable);var marker=Path.Combine(dir,Marker);
        var files=new List<string>();var selected=new List<string>();
        foreach(string p in Products){
            bool pick=p=="Studio"?o.Studio:o.BigScreen;
            if(!pick&&owned.ContainsKey(App(p))&&File.Exists(Exe(dir,p)))throw new IOException("此目录已安装 "+p+"。升级时请保留原有组件，或先卸载。");
            if(pick){selected.Add(p);files.Add(App(p));}
        }
        if(!o.Portable)files.Add(Uninstaller);
        foreach(string file in files)CheckFile(Path.Combine(dir,file),owned);
        var undo=new List<Action>();var backups=new List<string>();var temps=new List<string>();
        Directory.CreateDirectory(dir);
        try{
            var lines=new List<string>{o.Portable?"Prism10 portable":"Prism10 installed","Version|"+Version};
            var staged=new List<string>();
            foreach(string file in files){
                string temp=Path.Combine(dir,Guid.NewGuid().ToString("N")+".part");temps.Add(temp);
                WritePayload(file,temp,progress,staged.Count,files.Count);staged.Add(temp);lines.Add(file+"|"+Payload.Hashes[file]);
            }
            for(int i=0;i<files.Count;i++)Place(staged[i],Path.Combine(dir,files[i]),undo,backups);
            progress(91,"正在配置快捷方式");
            foreach(var p in selected){
                foreach(var desktop in new[]{true,false}){
                    if(desktop?!o.Desktop:(o.Portable||!o.StartMenu))continue;
                    var link=Link(p,desktop,o.Portable);Plain(link);var exe=Exe(dir,p);
                    if(File.Exists(link)&&!Same(Shortcut(link,null),exe))throw new IOException("同名快捷方式正指向其他位置："+link);
                    Directory.CreateDirectory(Path.GetDirectoryName(link));
                    var temp=Path.Combine(Path.GetDirectoryName(link),Guid.NewGuid().ToString("N")+".lnk");temps.Add(temp);
                    Shortcut(temp,exe);if(!Same(Shortcut(temp,null),exe))throw new IOException("快捷方式校验失败。");
                    Place(temp,link,undo,backups);
                }
            }
            if(!o.Portable){
                progress(95,"正在登记图片打开方式和卸载项");
                foreach(var p in selected)Register(dir,p,undo);
                RegisterSuite(dir,selected[0],undo);
            }
            var meta=Path.Combine(dir,Guid.NewGuid().ToString("N")+".tmp");temps.Add(meta);File.WriteAllLines(meta,lines);Place(meta,marker,undo,backups);
        }catch{
            undo.Reverse();foreach(var fn in undo)try{fn();}catch{}
            throw;
        }finally{foreach(var f in temps)try{File.Delete(f);}catch{}}
        foreach(var bak in backups)try{File.Delete(bak);}catch{}
        if(!o.Portable)Refresh();progress(100,"完成");
    }
    public static void Remove(string path,bool running){
        using(var gate=new System.Threading.Mutex(false,@"Local\Prism10.Suite.Setup")){
            bool active;try{active=gate.WaitOne(0);}catch(System.Threading.AbandonedMutexException){active=true;}
            if(!active)throw new IOException("另一项安装或卸载正在进行。");
            try{RemoveCore(path,running);}finally{gate.ReleaseMutex();}
        }
    }
    static void RemoveCore(string path,bool running){
        var dir=Full(path);if(!Same(Location(),dir))throw new IOException("当前目录不是已登记的 Prism 10 安装位置。");
        var owned=Owned(dir,false);if(!owned.ContainsKey(Uninstaller))throw new IOException("缺少安装清单，无法确认文件归属。");
        foreach(string p in Products)if(owned.ContainsKey(App(p)))CheckFile(Exe(dir,p),owned);
        var un=Path.Combine(dir,Uninstaller);if(HashFile(un)!=owned[Uninstaller])throw new IOException("卸载器校验失败。");
        foreach(string p in Products){
            if(!owned.ContainsKey(App(p)))continue;
            foreach(bool desktop in new[]{true,false}){
                string link=Link(p,desktop,false);
                if(File.Exists(link)&&Same(Shortcut(link,null),Exe(dir,p)))File.Delete(link);
            }
            Unregister(dir,p);File.Delete(Exe(dir,p));
        }
        Drop(Programs);File.Delete(Path.Combine(dir,Marker));Refresh();
        if(!running){File.Delete(un);if(Directory.GetFileSystemEntries(dir).Length==0)Directory.Delete(dir);return;}
        // The process image is locked until exit. Only remove the verified helper, never recurse.
        string ps=Path.Combine(Environment.SystemDirectory,@"WindowsPowerShell\v1.0\powershell.exe");
        var start=new ProcessStartInfo(ps,"-NoProfile -NonInteractive -Command \"Wait-Process -Id "+Process.GetCurrentProcess().Id+" -ErrorAction SilentlyContinue; $f=$env:PRISM_UNINSTALL_FILE; if ((Get-FileHash -LiteralPath $f).Hash -eq $env:PRISM_UNINSTALL_HASH) { [IO.File]::Delete($f); $d=[IO.Path]::GetDirectoryName($f); if (![IO.Directory]::GetFileSystemEntries($d).Length) { [IO.Directory]::Delete($d,$false) } }\"");
        start.UseShellExecute=false;start.CreateNoWindow=true;start.EnvironmentVariables["PRISM_UNINSTALL_FILE"]=un;start.EnvironmentVariables["PRISM_UNINSTALL_HASH"]=owned[Uninstaller];Process.Start(start);
    }
}
