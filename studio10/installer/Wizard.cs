using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Windows.Forms;

internal sealed class Wizard : Form
{
    static readonly Color Coal = Color.FromArgb(28, 29, 30);
    static readonly Color Plate = Color.FromArgb(40, 41, 43);
    static readonly Color Key = Color.FromArgb(58, 60, 63);
    static readonly Color Ink = Color.FromArgb(240, 240, 236);
    static readonly Color Silver = Color.FromArgb(181, 184, 185);
    static readonly Color Red = Color.FromArgb(193, 53, 29);
    readonly Options o;
    readonly Panel scroll = new Panel(), page = new Panel();
    readonly Panel header = new Panel(), footer = new Panel();
    readonly Label step, status;
    readonly Button next, cancel;
    readonly Font heading, small;
    readonly float dpi;
    readonly string[] destinations = new string[2];
    readonly bool[] shortcuts = new bool[2];
    bool busy, finished, portable, menuWanted;
    RadioButton installMode, extractMode;
    CheckBox studio, screen, desktop, startMenu;
    TextBox path;
    Panel progressFill;
    Label progressText, percent;
    int y;

    internal Wizard(Options o)
    {
        this.o = o;
        Text = "Prism 10.0.1 · 安装与便携解压";
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.None;
        BackColor = Coal;
        ForeColor = Ink;
        Font = new Font("Microsoft YaHei UI", 10F);
        heading = new Font(Font.FontFamily, 15F, FontStyle.Bold);
        small = new Font(Font.FontFamily, 9F);
        using (Graphics g = CreateGraphics()) dpi = g.DpiX / 96F;
        Rectangle area = Screen.FromControl(this).WorkingArea;
        int maxW = Math.Max(320, area.Width - D(36));
        int maxH = Math.Max(240, area.Height - D(54));
        MinimumSize = new Size(Math.Min(D(580), maxW), Math.Min(D(405), maxH));
        ClientSize = new Size(Math.Min(D(672), maxW - D(16)), Math.Min(D(578), maxH - D(38)));
        header.Height = D(74);
        header.Dock = DockStyle.Top;
        header.BackColor = Plate;
        footer.Height = D(68);
        footer.Dock = DockStyle.Bottom;
        footer.BackColor = Plate;
        scroll.Dock = DockStyle.Fill;
        scroll.AutoScroll = true;
        Controls.Add(scroll);
        Controls.Add(footer);
        Controls.Add(header);
        header.Controls.Add(new Panel { Left = D(24), Top = D(22), Width = D(4), Height = D(30), BackColor = Red });
        Label brand = Caption(header, "PRISM   /   10.0.1", 42, 12, 224, 50);
        brand.Font = heading;
        step = Caption(header, "", 275, 16, 240, 42);
        step.TextAlign = ContentAlignment.MiddleRight;
        step.ForeColor = Silver;
        status = Caption(footer, "", 24, 12, 200, 44);
        status.Font = small;
        status.ForeColor = Silver;
        next = ActionKey(footer, "", 0, 15, 128, true, delegate { if (finished) Close(); else BeginInstall(); });
        cancel = ActionKey(footer, "取消", 0, 15, 80, false, delegate { Close(); });
        AcceptButton = next;
        CancelButton = cancel;
        scroll.Controls.Add(page);
        scroll.Resize += delegate { Fit(); };
        footer.Resize += delegate { Fit(); };
        header.Resize += delegate { Fit(); };
        Fit();
        portable = o.Portable;
        destinations[0] = Engine.DefaultDir(false);
        destinations[1] = Engine.DefaultDir(true);
        if (!String.IsNullOrWhiteSpace(o.Destination)) destinations[portable ? 1 : 0] = o.Destination;
        menuWanted = o.StartMenu;
        shortcuts[0] = !portable && o.Desktop;
        shortcuts[1] = false;
        Configure();
    }

    int D(int value) { return (int)Math.Round(value * dpi); }
    int WidthUnits { get { return (int)Math.Round(page.Width / dpi); } }

    void Fit()
    {
        page.Width = Math.Max(D(516), scroll.ClientSize.Width - SystemInformation.VerticalScrollBarWidth);
        step.Width = Math.Max(0, header.ClientSize.Width - step.Left - D(24));
        next.Left = footer.ClientSize.Width - next.Width - D(24);
        cancel.Left = next.Left - cancel.Width - D(10);
        status.Width = Math.Max(0, cancel.Left - status.Left - D(6));
    }

    T Place<T>(Control parent, T item, int x, int top, int w, int h) where T : Control
    {
        item.SetBounds(D(x), D(top), D(w), D(h));
        parent.Controls.Add(item);
        return item;
    }

    Label Caption(Control parent, string text, int x, int top, int w, int h)
    {
        return Place(parent, new Label { Text = text, ForeColor = Ink, TextAlign = ContentAlignment.MiddleLeft,
            AutoEllipsis = true, UseMnemonic = false }, x, top, w, h);
    }

    Button ActionKey(Control parent, string text, int x, int top, int w, bool primary, Action click)
    {
        Button b = new Button { Text = text, ForeColor = Ink, BackColor = primary ? Red : Key,
            FlatStyle = FlatStyle.Flat, Cursor = Cursors.Hand, UseVisualStyleBackColor = false };
        b.FlatAppearance.BorderSize = 0;
        b.FlatAppearance.MouseOverBackColor = primary ? Color.FromArgb(218, 65, 38) : Color.FromArgb(73, 75, 78);
        b.Click += delegate { click(); };
        return Place(parent, b, x, top, w, 38);
    }

    void ResetPage(string title)
    {
        scroll.AutoScrollPosition = Point.Empty;
        while (page.Controls.Count > 0) page.Controls[0].Dispose();
        step.Text = title;
        y = 16;
    }

    void EndPage()
    {
        page.Height = D(y + 18);
        Fit();
        scroll.AutoScrollPosition = Point.Empty;
    }

    Label Line(string text, int h, bool title)
    {
        Label line = Caption(page, text, 24, y, WidthUnits - 48, h);
        line.Font = title ? heading : small;
        line.ForeColor = title ? Ink : Silver;
        line.Anchor |= AnchorStyles.Right;
        y += h;
        return line;
    }

    CheckBox Check(string text, int x, int top, int w, bool value)
    {
        return Place(page, new CheckBox { Text = text, Checked = value, ForeColor = Ink, Cursor = Cursors.Hand,
            UseVisualStyleBackColor = false, BackColor = Coal }, x, top, w, 32);
    }

    TextBox PathField(string value, bool readOnly)
    {
        TextBox box = Place(page, new TextBox { Text = value, ReadOnly = readOnly, BackColor = Plate,
            ForeColor = Ink, Font = Font, BorderStyle = BorderStyle.FixedSingle, AccessibleName = "目标文件夹" },
            24, y + 6, WidthUnits - (readOnly ? 48 : 144), 30);
        box.Anchor |= AnchorStyles.Right;
        box.Select(box.TextLength, 0);
        box.ScrollToCaret();
        return box;
    }

    void Configure()
    {
        ResetPage("01   /   安装选项");
        Line("选择使用方式", 38, true);
        installMode = Place(page, new RadioButton { Text = "安装到此电脑", Checked = !portable, Cursor = Cursors.Hand }, 24, y, 194, 34);
        extractMode = Place(page, new RadioButton { Text = "解压便携版", Checked = portable, Cursor = Cursors.Hand }, 244, y, 210, 34);
        y += 34;
        Label info = Line("", 46, false);
        Line("选择应用", 38, true);
        studio = Check("Studio   ·   数字暗房、RAW 显影与人像精修", 24, y, WidthUnits - 48, o.Studio);
        studio.Anchor |= AnchorStyles.Right;
        y += 32;
        screen = Check("BigScreen   ·   大屏演示、照片标注与多页画板", 24, y, WidthUnits - 48, o.BigScreen);
        screen.Anchor |= AnchorStyles.Right;
        y += 42;
        Line("目标文件夹", 38, true);
        path = PathField(destinations[portable ? 1 : 0], false);
        Button browse = ActionKey(page, "浏览…", WidthUnits - 110, y, 86, false, Browse);
        browse.Anchor = AnchorStyles.Top | AnchorStyles.Right;
        y += 52;
        desktop = Check("创建桌面快捷方式", 24, y, 212, shortcuts[portable ? 1 : 0]);
        startMenu = Check("添加到开始菜单", 244, y, 210, !portable && menuWanted);
        y += 40;
        Line("可只选一个应用，也可以同时选择两个。请使用独立的程序目录。", 42, false);
        EventHandler update = delegate {
            if (!installMode.Checked && !extractMode.Checked) return;
            if (portable != extractMode.Checked)
            {
                int old = portable ? 1 : 0;
                destinations[old] = path.Text;
                shortcuts[old] = desktop.Checked;
                if (!portable) menuWanted = startMenu.Checked;
                portable = extractMode.Checked;
                path.Text = destinations[1 - old];
                desktop.Checked = shortcuts[1 - old];
                startMenu.Checked = !portable && menuWanted;
            }
            startMenu.Enabled = !portable;
            info.Text = portable ? "只解压程序，不写入注册表，不添加开始菜单。桌面快捷方式可选。" :
                "安装后可在 Windows 设置中选择默认看图应用，也可稍后再设置。";
            next.Text = portable ? "开始解压" : "开始安装";
            next.Enabled = (studio.Checked || screen.Checked) && !String.IsNullOrWhiteSpace(path.Text);
            status.Text = !studio.Checked && !screen.Checked ? "请至少选择一个应用" :
                String.IsNullOrWhiteSpace(path.Text) ? "请选择目标文件夹" : (portable ? "便携模式" : "安装模式");
        };
        // Process only the newly selected radio; transient unchecked states must not reset edits.
        installMode.CheckedChanged += delegate { if (installMode.Checked) update(null, EventArgs.Empty); };
        extractMode.CheckedChanged += delegate { if (extractMode.Checked) update(null, EventArgs.Empty); };
        studio.CheckedChanged += update;
        screen.CheckedChanged += update;
        path.TextChanged += update;
        update(null, EventArgs.Empty);
        EndPage();
    }

    void Browse()
    {
        using (FolderBrowserDialog dlg = new FolderBrowserDialog())
        {
            dlg.Description = portable ? "选择便携版解压目录" : "选择安装目录";
            if (Directory.Exists(path.Text)) dlg.SelectedPath = path.Text;
            if (dlg.ShowDialog(this) == DialogResult.OK) path.Text = dlg.SelectedPath;
        }
    }

    void Alert(string title, Exception ex)
    {
        MessageBox.Show(this, title + "\r\n\r\n" + ex.GetBaseException().Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }

    void BeginInstall()
    {
        if (busy || finished || !next.Enabled) return;
        try
        {
            string target = path.Text.Trim().Trim('"');
            if (!(target.StartsWith(@"\\") || (target.Length >= 3 && target[1] == ':' && (target[2] == '\\' || target[2] == '/'))))
                throw new ArgumentException("请使用完整路径，例如 D:\\Apps\\Prism。 ");
            target = Path.GetFullPath(target);
            if (String.Equals(target.TrimEnd('\\'), Path.GetPathRoot(target).TrimEnd('\\'), StringComparison.OrdinalIgnoreCase) || File.Exists(target))
                throw new ArgumentException("请指定独立文件夹，不能使用磁盘根目录或已有文件。 ");
            o.Destination = target;
            o.Studio = studio.Checked;
            o.BigScreen = screen.Checked;
            o.Desktop = desktop.Checked;
            o.Portable = portable;
            o.StartMenu = !portable && startMenu.Checked;
        }
        catch (Exception ex) { Alert("目标文件夹无效，请重新选择。", ex); return; }
        try { if (!Engine.RequestClose(o, this)) return; }
        catch (Exception ex) { Alert("请检查目标目录和正在使用的文件。", ex); return; }
        busy = true;
        cancel.Enabled = next.Enabled = false;
        status.Text = "正在处理，请勿关闭窗口";
        ResetPage("02   /   写入文件");
        y += 22;
        Line(portable ? "正在解压便携版" : "正在安装应用", 48, true);
        PathField(o.Destination, true);
        y += 66;
        progressText = Line("正在准备…", 54, false);
        Panel track = Place(page, new Panel { BackColor = Key }, 24, y, WidthUnits - 48, 6);
        track.Anchor |= AnchorStyles.Right;
        progressFill = new Panel { Dock = DockStyle.Left, Width = 0, BackColor = Red };
        track.Controls.Add(progressFill);
        y += 12;
        percent = Line("0%", 36, false);
        percent.TextAlign = ContentAlignment.MiddleRight;
        EndPage();
        try
        {
            Thread worker = new Thread(new ThreadStart(InstallFiles));
            worker.IsBackground = true;
            worker.SetApartmentState(ApartmentState.STA);
            worker.Start();
        }
        catch (Exception ex) { Complete(ex); }
    }

    void InstallFiles()
    {
        Exception failure = null;
        try
        {
            Engine.Install(o, delegate(int n, string message) {
                BeginInvoke((Action)delegate {
                    if (!busy) return;
                    int value = Math.Max(0, Math.Min(100, n));
                    progressText.Text = message;
                    percent.Text = value + "%";
                    progressFill.Width = progressFill.Parent.ClientSize.Width * value / 100;
                });
            });
        }
        catch (Exception ex) { failure = ex; }
        BeginInvoke((Action)delegate { Complete(failure); });
    }

    void Complete(Exception failure)
    {
        busy = false;
        next.Enabled = cancel.Enabled = true;
        if (failure != null)
        {
            Configure();
            desktop.Checked = o.Desktop;
            path.Text = o.Destination;
            Alert((portable ? "解压" : "安装") + "未完成。请检查目录权限、磁盘空间和程序占用后重试。", failure);
            return;
        }
        finished = true;
        cancel.Visible = false;
        CancelButton = next;
        next.Text = "完成";
        status.Text = "Prism 10.0.1";
        ResetPage("03   /   完成");
        Line(portable ? "便携版已解压" : "安装已完成", 48, true);
        Line("程序位置   ·   可选中并复制", 28, false);
        PathField(o.Destination, true);
        y += 50;
        if (o.Studio) Product("Studio");
        if (o.BigScreen) Product("BigScreen");
        y += 8;
        ActionKey(page, "打开文件夹", 24, y, 152, false, delegate { Open(o.Destination); });
        if (!o.Portable)
            ActionKey(page, "系统默认应用", 188, y, 174, false, delegate { Open("ms-settings:defaultapps"); });
        y += 52;
        Line(o.Portable ? "便携版未注册默认应用。移动文件夹后，请重新创建桌面快捷方式。" :
            "设置默认应用需由你在 Windows 中确认。选择应用后，按需要指定图片格式。", 52, false);
        EndPage();
        next.Focus();
    }

    string LinkStatus(string product, bool desk)
    {
        if (!(desk ? o.Desktop : o.StartMenu)) return "未选择";
        return File.Exists(Engine.Link(product, desk, o.Portable)) ? "已创建" : "未找到";
    }

    void Product(string product)
    {
        ActionKey(page, "启动 " + product, 24, y, 152, false, delegate {
            try { Engine.Launch(o, product); }
            catch (Exception ex) { Alert("无法启动 " + product + "，请检查程序文件。", ex); }
        });
        if (!o.Portable)
            ActionKey(page, "设为默认 · " + product, 188, y, 204, false, delegate {
                try { Engine.OpenDefaults(product); }
                catch (Exception ex) { Alert("无法打开关联设置，请使用系统默认应用页面。", ex); }
            });
        y += 42;
        Line("桌面：" + LinkStatus(product, true) + "      开始菜单：" + (o.Portable ? "便携版不添加" : LinkStatus(product, false)), 30, false);
        y += 10;
    }

    void Open(string item)
    {
        try { Process.Start(new ProcessStartInfo(item) { UseShellExecute = true }); }
        catch (Exception ex) { Alert("无法打开，请在 Windows 中手动访问。", ex); }
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        base.OnFormClosing(e);
        if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        if (disposing) { heading.Dispose(); small.Dispose(); }
    }
}
