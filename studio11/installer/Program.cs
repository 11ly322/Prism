using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;

internal static class Program
{
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    [STAThread]
    static int Main(string[] args)
    {
        SetProcessDPIAware();
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool silent = false;
        for (int i = 0; i < args.Length; i++)
            if (args[i].Equals("/s", StringComparison.OrdinalIgnoreCase) || args[i].Equals("/silent", StringComparison.OrdinalIgnoreCase) || args[i].Equals("--silent", StringComparison.OrdinalIgnoreCase)) silent = true;
        try
        {
#if UNINSTALL
            if (args.Length >= 3 && args[0].Equals("/helper", StringComparison.OrdinalIgnoreCase))
            {
                int pid = Int32.Parse(args[2]);
                bool purgeHelper = args.Length > 3 && args[3] == "1";
                Engine.Helper(args[1], pid, purgeHelper);
                return 0;
            }
            string root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            if (!Engine.IsPrismInstall(root))
            {
                if (!silent) MessageBox.Show("此文件夹不是 Prism 11 安装目录，已停止卸载。", "Prism 11", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return 1;
            }
            bool purge = Array.Exists(args, a => a.Equals("/purge", StringComparison.OrdinalIgnoreCase));
            if (!silent)
            {
                DialogResult answer = MessageBox.Show(
                    "卸载 Prism 11 的 Studio、BigScreen 和启动器。\r\n\r\n目录：" + root +
                    "\r\n\r\n是否同时删除本机编辑数据（Data 文件夹）？\r\n\r\n“是”同时删除；“否”保留 Data 供以后恢复；“取消”退出。",
                    "卸载 Prism 11", MessageBoxButtons.YesNoCancel, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2);
                if (answer == DialogResult.Cancel) return 0;
                purge = answer == DialogResult.Yes;
            }
            Engine.StartUninstall(root, purge);
            return 0;
#else
            Options o = new Options();
            bool studio = false, screen = false;
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i];
                string low = a.ToLowerInvariant();
                if (low == "/s" || low == "/silent" || low == "--silent" || low == "/nodesktop" || low == "/nostartmenu" || low == "/portable" || low == "--portable") continue;
                if (low == "/studio") { studio = true; continue; }
                if (low == "/bigscreen") { screen = true; continue; }
                if (low == "/dir" || low == "--dir")
                {
                    if (i + 1 >= args.Length) throw new ArgumentException("缺少 /Dir 路径");
                    o.Destination = args[++i]; continue;
                }
                if (low.StartsWith("/dir=") && a.Length > 5) { o.Destination = a.Substring(5); continue; }
                if (low.StartsWith("--dir=") && a.Length > 6) { o.Destination = a.Substring(6); continue; }
                throw new ArgumentException("无法识别的参数：" + a);
            }
            o.Studio = studio || !screen;
            o.BigScreen = screen || !studio;
            if (String.IsNullOrWhiteSpace(o.Destination)) o.Destination = Engine.DefaultDir();
            if (silent)
            {
                string error = Engine.ValidateTarget(o.Destination, true);
                if (error != null) return 1;
                Engine.Install(o, delegate(int n, string message) { });
            }
            else
            {
                Application.Run(new Wizard(o));
            }
            return 0;
#endif
        }
        catch (Exception e)
        {
            if (!silent) MessageBox.Show(e.Message + "\r\n请检查目标目录权限和可用空间。", "Prism 11", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
