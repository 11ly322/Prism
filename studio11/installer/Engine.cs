using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly:AssemblyVersion("11.0.0.0")]
[assembly:AssemblyFileVersion("11.0.0.0")]
[assembly:AssemblyProduct("Prism 11")]
[assembly:AssemblyCompany("Prism")]
[assembly:AssemblyTitle("Prism 11.0.0 Setup")]

internal sealed class Options
{
    public bool Studio = true;
    public bool BigScreen = true;
    public bool Purge = false;
    public string Destination;
}

internal static class Engine
{
    internal const string Version = "11.0.0";
    internal const string Marker = "INSTALL.txt";
    internal const string Uninstaller = "Uninstall-Prism11.exe";
    internal static readonly string[] Products = { "Studio", "BigScreen" };

    public static string ExeName(string product)
    {
        return "Prism-11.0.0-" + product + "-x64.exe";
    }

    public static string SystemDriveRoot()
    {
        return Path.GetPathRoot(Environment.SystemDirectory).TrimEnd('\\');
    }

    public static bool IsOnSystemDrive(string path)
    {
        string full = Path.GetFullPath(path).TrimEnd('\\');
        string root = Path.GetPathRoot(full).TrimEnd('\\');
        return String.Equals(root, SystemDriveRoot(), StringComparison.OrdinalIgnoreCase);
    }

    public static bool IsPrismInstall(string dir)
    {
        try
        {
            string marker = Path.Combine(dir, Marker);
            return File.Exists(marker) && File.ReadAllText(marker, Encoding.UTF8).IndexOf("Prism 11.0.0", StringComparison.OrdinalIgnoreCase) >= 0;
        }
        catch { return false; }
    }

    public static string DefaultDir()
    {
        string preferred = null;
        foreach (DriveInfo drive in DriveInfo.GetDrives())
        {
            try
            {
                if (!drive.IsReady) continue;
                if (drive.DriveType != DriveType.Fixed && drive.DriveType != DriveType.Removable) continue;
                string root = drive.Name.TrimEnd('\\');
                if (String.Equals(root, SystemDriveRoot(), StringComparison.OrdinalIgnoreCase)) continue;
                if (drive.AvailableFreeSpace < 700L * 1024L * 1024L) continue;
                string candidate = Path.Combine(drive.Name, "Prism11");
                if (String.Equals(drive.Name.Substring(0, 1), "D", StringComparison.OrdinalIgnoreCase)) return candidate;
                if (preferred == null) preferred = candidate;
            }
            catch { }
        }
        return preferred;
    }

    public static string ValidateTarget(string target, bool installing)
    {
        if (String.IsNullOrWhiteSpace(target)) return "请选择安装文件夹";
        target = target.Trim().Trim('"');
        if (target.Length < 3 || target.IndexOf(':') != 1)
            return "请使用完整路径，例如 D:\\Prism11";
        string full;
        try { full = Path.GetFullPath(target); }
        catch { return "路径格式无效"; }
        if (IsOnSystemDrive(full)) return "不能安装在系统盘（C 盘）。请选择其他磁盘上的文件夹";
        string root = Path.GetPathRoot(full).TrimEnd('\\');
        if (String.Equals(full.TrimEnd('\\'), root, StringComparison.OrdinalIgnoreCase))
            return "不能使用磁盘根目录，请指定独立文件夹";
        if (File.Exists(full)) return "目标路径是已有文件";
        if (Directory.Exists(full))
        {
            bool empty;
            try { empty = Directory.GetFileSystemEntries(full).Length == 0; }
            catch { return "无法读取目标文件夹，请检查权限"; }
            if (!empty && installing && !IsPrismInstall(full))
                return "目标文件夹已有其他内容。请选择空文件夹或旧版 Prism 11 安装目录";
        }
        return null;
    }

    static Stream Resource(string suffix)
    {
        Assembly asm = Assembly.GetExecutingAssembly();
        foreach (string name in asm.GetManifestResourceNames())
            if (name.Equals(suffix, StringComparison.OrdinalIgnoreCase) || name.EndsWith("." + suffix, StringComparison.OrdinalIgnoreCase))
                return asm.GetManifestResourceStream(name);
        throw new InvalidOperationException("安装包缺少资源：" + suffix);
    }

    static void ExtractZip(string resource, string destination)
    {
        string root = Path.GetFullPath(destination);
        using (Stream stream = Resource(resource))
        using (ZipArchive zip = new ZipArchive(stream, ZipArchiveMode.Read))
        {
            foreach (ZipArchiveEntry entry in zip.Entries)
            {
                string name = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                string target = Path.GetFullPath(Path.Combine(root, name));
                if (!target.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
                    throw new IOException("安装包包含不安全的路径");
                if (String.IsNullOrEmpty(entry.Name))
                {
                    Directory.CreateDirectory(target);
                    continue;
                }
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                using (Stream input = entry.Open())
                using (FileStream output = new FileStream(target, FileMode.Create, FileAccess.Write, FileShare.None))
                {
                    byte[] buffer = new byte[1024 * 128];
                    int read;
                    while ((read = input.Read(buffer, 0, buffer.Length)) > 0) output.Write(buffer, 0, read);
                }
            }
        }
    }

    static void WriteText(string path, string text)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        File.WriteAllText(path, text, new UTF8Encoding(false));
    }

    static void DeleteIfExists(string path)
    {
        if (File.Exists(path)) File.Delete(path);
        else if (Directory.Exists(path)) Directory.Delete(path, true);
    }

    static void MoveIfExists(string path, string backup)
    {
        if (!File.Exists(path) && !Directory.Exists(path)) return;
        Directory.CreateDirectory(backup);
        string destination = Path.Combine(backup, Path.GetFileName(path));
        if (Directory.Exists(path)) Directory.Move(path, destination);
        else File.Move(path, destination);
    }

    static string Launcher(string product, string exe)
    {
        string target = ExeName(product);
        return "@echo off\r\nstart \"\" \"%~dp0" + product + "\\" + target + "\"\r\n";
    }

    public static void Install(Options o, Action<int, string> report)
    {
        if (report == null) report = delegate { };
        string error = ValidateTarget(o.Destination, true);
        if (error != null) throw new InvalidOperationException(error);
        if (!o.Studio && !o.BigScreen) throw new InvalidOperationException("请至少选择一个应用");
        string target = Path.GetFullPath(o.Destination.Trim().Trim('"'));
        Directory.CreateDirectory(target);
        string backup = Path.Combine(target, "Data", "Temp", "installer-backup-" + Guid.NewGuid().ToString("N"));
        bool existed = IsPrismInstall(target);
        string[] appDirs = o.Studio && o.BigScreen ? new string[] { "Studio", "BigScreen" } : (o.Studio ? new string[] { "Studio" } : new string[] { "BigScreen" });
        List<string> fileList = new List<string>();
        fileList.Add(Uninstaller); fileList.Add(Marker);
        if (o.Studio) fileList.Add("Start Prism Studio.cmd");
        if (o.BigScreen) fileList.Add("Start Prism BigScreen.cmd");
        string[] files = fileList.ToArray();
        try
        {
            Directory.CreateDirectory(backup);
            if (existed)
            {
                foreach (string dir in appDirs) MoveIfExists(Path.Combine(target, dir), backup);
                foreach (string file in files) MoveIfExists(Path.Combine(target, file), backup);
            }
            else
            {
                // A non-empty fresh directory was accepted only by explicit validation; Data may already exist.
            }
            Directory.CreateDirectory(Path.Combine(target, "Data", "Studio"));
            Directory.CreateDirectory(Path.Combine(target, "Data", "BigScreen"));
            Directory.CreateDirectory(Path.Combine(target, "Data", "Temp"));
            Directory.CreateDirectory(Path.Combine(target, "Data", "Cache"));
            Directory.CreateDirectory(Path.Combine(target, "Licenses"));
            if (o.Studio)
            {
                report(8, "正在展开 Studio…");
                ExtractZip("PrismStudio.zip", Path.Combine(target, "Studio"));
                report(44, "Studio 已写入");
            }
            if (o.BigScreen)
            {
                report(50, "正在展开 BigScreen…");
                ExtractZip("PrismBigScreen.zip", Path.Combine(target, "BigScreen"));
                report(88, "BigScreen 已写入");
            }
            report(92, "正在写入启动器和卸载器…");
            using (Stream resource = Resource("PrismUninstaller.exe"))
            using (FileStream outFile = new FileStream(Path.Combine(target, Uninstaller), FileMode.Create, FileAccess.Write, FileShare.None))
                resource.CopyTo(outFile);
            if (o.Studio) WriteText(Path.Combine(target, "Start Prism Studio.cmd"), Launcher("Studio", ExeName("Studio")));
            if (o.BigScreen) WriteText(Path.Combine(target, "Start Prism BigScreen.cmd"), Launcher("BigScreen", ExeName("BigScreen")));
            WriteText(Path.Combine(target, Marker),
                "Prism 11.0.0\r\n" +
                "安装目录：" + target + "\r\n" +
                "应用、模型、设置、编辑记录、缓存和临时文件都保存在这个目录中。\r\n" +
                "不写入注册表、AppData、开始菜单、桌面快捷方式或图片默认应用。\r\n" +
                "Data\\Studio 与 Data\\BigScreen 保存用户数据；升级安装不会删除它们。\r\n" +
                "启动：Start Prism Studio.cmd / Start Prism BigScreen.cmd\r\n" +
                "卸载：Uninstall-Prism11.exe（默认保留 Data，可另行选择清除）。\r\n");
            WriteText(Path.Combine(target, "Licenses", "README.txt"),
                "Prism 11.0.0 使用 MIT 许可。随包字体为 Noto Sans SC 与 IBM Plex，按 SIL OFL 许可分发；" +
                "图标来自 Lucide，按 ISC 许可分发；其他第三方许可位于各应用目录及 data/fonts、icons 中。\r\n");
            DeleteIfExists(backup);
            report(100, "安装完成");
        }
        catch
        {
            // Restore the previous app folders and files. Existing user Data is never removed.
            try
            {
                foreach (string dir in appDirs) DeleteIfExists(Path.Combine(target, dir));
                foreach (string file in files) DeleteIfExists(Path.Combine(target, file));
                Directory.CreateDirectory(backup);
                foreach (string dir in appDirs)
                {
                    string old = Path.Combine(backup, dir);
                    if (Directory.Exists(old)) Directory.Move(old, Path.Combine(target, dir));
                }
                foreach (string file in files)
                {
                    string old = Path.Combine(backup, file);
                    if (File.Exists(old)) File.Move(old, Path.Combine(target, file));
                }
                try
                {
                    if (Directory.Exists(backup) && Directory.GetFileSystemEntries(backup).Length == 0)
                        Directory.Delete(backup);
                }
                catch { }
            }
            catch { }
            throw;
        }
    }

    public static void StartUninstall(string root, bool purge)
    {
        root = Path.GetFullPath(root).TrimEnd('\\');
        if (!IsPrismInstall(root)) throw new InvalidOperationException("找不到 Prism 11 安装记录，拒绝删除。");
        string helper = Path.Combine(root, ".prism-uninstall-helper.exe");
        File.Copy(Assembly.GetExecutingAssembly().Location, helper, true);
        ProcessStartInfo info = new ProcessStartInfo(helper,
            "/helper \"" + root + "\" " + Process.GetCurrentProcess().Id + " " + (purge ? "1" : "0"));
        info.UseShellExecute = false;
        info.CreateNoWindow = true;
        info.WorkingDirectory = root;
        Process.Start(info);
    }

    public static void Helper(string root, int parentPid, bool purge)
    {
        try
        {
            Process parent = Process.GetProcessById(parentPid);
            if (parent.Id != Process.GetCurrentProcess().Id) parent.WaitForExit(3000);
        }
        catch { }
        Thread.Sleep(350);
        Cleanup(root, purge);
    }

    public static void Cleanup(string root, bool purge)
    {
        root = Path.GetFullPath(root).TrimEnd('\\');
        if (!IsPrismInstall(root)) return;
        string[] dirs = { "Studio", "BigScreen", "Licenses" };
        foreach (string dir in dirs) DeleteIfExists(Path.Combine(root, dir));
        string[] files = { Uninstaller, Marker, "Start Prism Studio.cmd", "Start Prism BigScreen.cmd" };
        foreach (string file in files) { try { File.Delete(Path.Combine(root, file)); } catch { } }
        if (purge) DeleteIfExists(Path.Combine(root, "Data"));
        string helper = Assembly.GetExecutingAssembly().Location;
        string command = "/c ping 127.0.0.1 -n 2 >nul & del /f /q \"" + helper + "\"";
        if (purge) command += " & rmdir /s /q \"" + root + "\"";
        else command += " & rmdir \"" + root + "\" 2>nul";
        try
        {
            Process.Start(new ProcessStartInfo("cmd.exe", command)
            {
                CreateNoWindow = true, UseShellExecute = false, WindowStyle = ProcessWindowStyle.Hidden
            });
        }
        catch { }
    }
}
