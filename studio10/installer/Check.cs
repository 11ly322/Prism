#if TEST
using System;
using System.IO;
using Microsoft.Win32;

internal static class Check {
    static void Expect(bool ok,string label){if(!ok)throw new Exception(label);Console.WriteLine("PASS "+label);}
    static string Key(string key){return @"Software\"+Engine.TestId+@"\"+key;}
    static string Value(string path,string name){using(var k=Registry.CurrentUser.OpenSubKey(Key(path)))return k==null?null:k.GetValue(name) as string;}
    static void Install(Options o){Engine.Install(o,delegate(int i,string message){});}
    [STAThread] static void Main(){
        var dir=Path.Combine(Path.GetTempPath(),Engine.TestId);Engine.Sandbox=dir;
        var dest=Path.Combine(dir,"相片 & Setup's space");var first=Path.Combine(dest,"Prism10-Studio.exe");
        var second=Path.Combine(dest,"Prism10-BigScreen.exe");var photo=Path.Combine(dest,"keep.jpg");
        var options=new Options{Destination=dest,BigScreen=false};
        string uninstall=@"Software\Microsoft\Windows\CurrentVersion\Uninstall\Prism10.Suite";
        string apps=@"Software\RegisteredApplications";
        try{
            Expect(!Directory.Exists(dir)&&Registry.CurrentUser.OpenSubKey(@"Software\"+Engine.TestId)==null,"isolated test roots");
            Install(options);
            Expect(File.Exists(first)&&!File.Exists(second)&&Value(uninstall,"InstallLocation")==dest,"Studio only and uninstall record");
            Expect(Value(apps,"Prism 10 Studio")!=null&&Value(apps,"Prism 10 BigScreen")==null,"only selected default-app candidate");
            Expect(File.Exists(Engine.Link("Studio",true,false))&&File.Exists(Engine.Link("Studio",false,false)),"desktop and Start menu links");
            File.WriteAllText(photo,"leave untouched");
            options.BigScreen=true;
            using(var locked=File.Open(first,FileMode.Open,FileAccess.Read,FileShare.None)){
                bool refused=false;try{Install(options);}catch(IOException){refused=true;}
                Expect(refused&&!File.Exists(second),"in-use file refused without closing user processes");
            }
            Install(options);
            Expect(File.Exists(second)&&Value(apps,"Prism 10 BigScreen")!=null,"upgrade adds component");
            foreach(var ext in Payload.Extensions){
                string id=Value(@"Software\Prism10\Studio\Capabilities\FileAssociations",ext);
                if(id!="Prism10.Studio.Image"||Value(@"Software\Classes\"+ext,"")!=null)throw new Exception(ext);
            }
            Expect(Value(@"Software\Classes\Prism10.BigScreen.Image\shell\open\command","")=="\""+second+"\" \"%1\"",Payload.Extensions.Length+" formats, quoted file argument and no forced defaults");
            Engine.Remove(dest,false);
            Expect(!File.Exists(first)&&!File.Exists(second)&&File.ReadAllText(photo)=="leave untouched"&&Directory.GetFiles(dest).Length==1,"uninstall preserves unrelated data");
            Expect(Value(uninstall,"InstallLocation")==null&&Value(apps,"Prism 10 Studio")==null&&!File.Exists(Engine.Link("Studio",true,false))&&!File.Exists(Engine.Link("BigScreen",false,false)),"unregister and unlink");
            File.WriteAllText(first,"unowned");bool blocked=false;
            try{Install(options);}catch(IOException){blocked=true;}
            Expect(blocked&&File.ReadAllText(first)=="unowned","unmanaged target protected");
            File.Delete(first);
            try{Engine.Install(options,delegate(int n,string text){if(n==95)throw new InvalidOperationException("test fault");});}catch(InvalidOperationException){}
            Expect(!File.Exists(first)&&!File.Exists(second)&&!File.Exists(Engine.Link("Studio",true,false)),"rollback after simulated shortcut phase failure");
        }finally{
            if(Engine.TestId.StartsWith("PrismTest")&&Engine.TestId.Length==41&&Path.GetDirectoryName(dir)==Path.GetTempPath().TrimEnd('\\')){
                Registry.CurrentUser.DeleteSubKeyTree(@"Software\"+Engine.TestId,false);
                if(Directory.Exists(dir))Directory.Delete(dir,true);
            }
        }
    }
}
#endif
