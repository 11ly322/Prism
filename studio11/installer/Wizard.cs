using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Windows.Forms;

internal sealed class Wizard : Form
{
    readonly Options o;
    readonly TextBox pathBox;
    readonly CheckBox studioBox, screenBox;
    readonly Button browseBox, nextButton, cancelButton;
    readonly Label hintLabel, progressLabel, statusLabel;
    readonly Panel progressTrack, progressFill;
    readonly Font titleFont, bodyFont, smallFont;
    bool busy, finished;

    internal Wizard(Options o)
    {
        this.o = o;
        Text = "Prism 11.0.0 · 单文件夹安装";
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(17, 15, 13);
        ForeColor = Color.FromArgb(234, 231, 227);
        Font = new Font("Microsoft YaHei UI", 9.5F);
        titleFont = new Font(Font.FontFamily, 17F, FontStyle.Bold);
        bodyFont = new Font(Font.FontFamily, 10F);
        smallFont = new Font(Font.FontFamily, 8.5F);
        MinimumSize = new Size(680, 520);
        ClientSize = new Size(720, 560);
        AutoScaleMode = AutoScaleMode.Dpi;

        Panel header = new Panel { Dock = DockStyle.Top, Height = 76, BackColor = Color.FromArgb(26, 24, 21) };
        Controls.Add(header);
        header.Controls.Add(new Panel { Left = 24, Top = 22, Width = 5, Height = 32, BackColor = Color.FromArgb(221, 155, 88) });
        Label brand = new Label { Text = "Prism", Left = 42, Top = 14, Width = 260, Height = 38, ForeColor = ForeColor, Font = titleFont };
        header.Controls.Add(brand);
        Label edition = new Label { Text = "11.0.0 · 安装", Left = 44, Top = 47, Width = 260, Height = 20, ForeColor = Color.FromArgb(156, 151, 147), Font = smallFont };
        header.Controls.Add(edition);

        Label body = new Label
        {
            Text = "Studio 修图，BigScreen 演示。所有应用、模型、设置、编辑记录、缓存和临时文件都放入同一个安装目录。",
            Left = 24, Top = 94, Width = 672, Height = 44, ForeColor = Color.FromArgb(234, 231, 227), Font = bodyFont
        };
        Controls.Add(body);

        Label pathLabel = new Label { Text = "安装文件夹（必须位于非系统盘）", Left = 24, Top = 148, Width = 420, Height = 22, ForeColor = Color.FromArgb(156, 151, 147), Font = smallFont };
        Controls.Add(pathLabel);
        pathBox = new TextBox
        {
            Left = 24, Top = 172, Width = 566, Height = 32, BackColor = Color.FromArgb(36, 33, 30),
            ForeColor = ForeColor, BorderStyle = BorderStyle.FixedSingle, Font = bodyFont
        };
        pathBox.Text = String.IsNullOrWhiteSpace(o.Destination) ? Engine.DefaultDir() : o.Destination;
        Controls.Add(pathBox);
        browseBox = ButtonEm("浏览…", 600, 171, 96, false);
        browseBox.Click += delegate { Browse(); };
        Controls.Add(browseBox);

        studioBox = new CheckBox { Text = "Studio · 数字暗房、RAW 显影与人像精修", Left = 24, Top = 222, Width = 540, Height = 28, Checked = o.Studio, ForeColor = ForeColor, BackColor = BackColor, FlatStyle = FlatStyle.Flat };
        screenBox = new CheckBox { Text = "BigScreen · 大屏展示、照片标注与 64 页画板", Left = 24, Top = 256, Width = 540, Height = 28, Checked = o.BigScreen, ForeColor = ForeColor, BackColor = BackColor, FlatStyle = FlatStyle.Flat };
        Controls.Add(studioBox);
        Controls.Add(screenBox);

        hintLabel = new Label { Left = 24, Top = 300, Width = 672, Height = 72, ForeColor = Color.FromArgb(156, 151, 147), Font = smallFont };
        Controls.Add(hintLabel);

        progressLabel = new Label { Left = 24, Top = 382, Width = 672, Height = 24, ForeColor = Color.FromArgb(221, 155, 88), Font = bodyFont, Visible = false };
        Controls.Add(progressLabel);
        progressTrack = new Panel { Left = 24, Top = 414, Width = 672, Height = 6, BackColor = Color.FromArgb(54, 50, 46), Visible = false };
        Controls.Add(progressTrack);
        progressFill = new Panel { Left = 0, Top = 0, Width = 0, Height = 6, BackColor = Color.FromArgb(221, 155, 88) };
        progressTrack.Controls.Add(progressFill);

        Panel footer = new Panel { Dock = DockStyle.Bottom, Height = 74, BackColor = Color.FromArgb(26, 24, 21) };
        Controls.Add(footer);
        statusLabel = new Label { Left = 24, Top = 25, Width = 360, Height = 28, ForeColor = Color.FromArgb(156, 151, 147), Font = smallFont };
        footer.Controls.Add(statusLabel);
        nextButton = ButtonEm("开始安装", 558, 18, 140, true);
        nextButton.Click += delegate { if (finished) Close(); else StartInstall(); };
        footer.Controls.Add(nextButton);
        cancelButton = ButtonEm("取消", 474, 18, 72, false);
        cancelButton.Click += delegate { Close(); };
        footer.Controls.Add(cancelButton);
        AcceptButton = nextButton;
        CancelButton = cancelButton;

        studioBox.CheckedChanged += delegate { RefreshState(); };
        screenBox.CheckedChanged += delegate { RefreshState(); };
        pathBox.TextChanged += delegate { RefreshState(); };
        RefreshState();
    }

    Button ButtonEm(string text, int x, int y, int w, bool primary)
    {
        Button b = new Button
        {
            Text = text, Left = x, Top = y, Width = w, Height = 34, FlatStyle = FlatStyle.Flat,
            BackColor = primary ? Color.FromArgb(221, 155, 88) : Color.FromArgb(43, 40, 37),
            ForeColor = primary ? Color.FromArgb(22, 16, 11) : Color.FromArgb(234, 231, 227),
            Font = bodyFont, Cursor = Cursors.Hand
        };
        b.FlatAppearance.BorderSize = 0;
        b.FlatAppearance.MouseOverBackColor = primary ? Color.FromArgb(232, 173, 112) : Color.FromArgb(51, 48, 44);
        return b;
    }

    void RefreshState()
    {
        string error = Engine.ValidateTarget(pathBox.Text, true);
        if (studioBox.Checked == false && screenBox.Checked == false) error = "请至少选择一个应用";
        hintLabel.Text =
            "不会写入注册表、AppData、开始菜单、桌面快捷方式或图片默认应用。\r\n" +
            "升级安装只替换应用文件夹，保留 Data 中的设置、编辑记录和项目。\r\n" +
            "启动时使用安装目录里的 Start Prism Studio.cmd 或 Start Prism BigScreen.cmd。";
        if (error != null) hintLabel.Text = error + "\r\n\r\n" + hintLabel.Text;
        hintLabel.ForeColor = error == null ? Color.FromArgb(156, 151, 147) : Color.FromArgb(214, 101, 89);
        nextButton.Enabled = error == null;
        statusLabel.Text = error == null ? "准备安装" : "请先修正目标文件夹";
    }

    void Browse()
    {
        using (FolderBrowserDialog dlg = new FolderBrowserDialog())
        {
            dlg.Description = "选择非系统盘中的空文件夹或旧的 Prism 11 安装目录";
            if (Directory.Exists(pathBox.Text)) dlg.SelectedPath = pathBox.Text;
            if (dlg.ShowDialog(this) == DialogResult.OK) pathBox.Text = dlg.SelectedPath;
        }
    }

    void StartInstall()
    {
        if (busy) return;
        string error = Engine.ValidateTarget(pathBox.Text, true);
        if (error != null) { MessageBox.Show(this, error, "Prism 11", MessageBoxButtons.OK, MessageBoxIcon.Warning); return; }
        o.Destination = Path.GetFullPath(pathBox.Text.Trim().Trim('"'));
        o.Studio = studioBox.Checked;
        o.BigScreen = screenBox.Checked;
        busy = true;
        nextButton.Enabled = cancelButton.Enabled = browseBox.Enabled = pathBox.Enabled = studioBox.Enabled = screenBox.Enabled = false;
        progressLabel.Visible = progressTrack.Visible = true;
        progressLabel.Text = "正在准备…";
        statusLabel.Text = "请勿关闭窗口";
        Thread worker = new Thread(new ThreadStart(InstallFiles));
        worker.IsBackground = true;
        worker.Start();
    }

    void InstallFiles()
    {
        Exception failure = null;
        try
        {
            Engine.Install(o, delegate(int value, string message)
            {
                BeginInvoke((Action)delegate
                {
                    if (!busy) return;
                    progressLabel.Text = message;
                    progressFill.Width = progressTrack.ClientSize.Width * Math.Max(0, Math.Min(100, value)) / 100;
                });
            });
        }
        catch (Exception ex) { failure = ex; }
        BeginInvoke((Action)delegate { Complete(failure); });
    }

    void Complete(Exception failure)
    {
        busy = false;
        cancelButton.Enabled = true;
        if (failure != null)
        {
            browseBox.Enabled = pathBox.Enabled = studioBox.Enabled = screenBox.Enabled = true;
            progressLabel.Visible = progressTrack.Visible = false;
            statusLabel.Text = "安装未完成";
            RefreshState();
            MessageBox.Show(this, "安装未完成：" + failure.GetBaseException().Message, "Prism 11", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        finished = true;
        nextButton.Text = "完成";
        nextButton.Enabled = true;
        cancelButton.Visible = false;
        progressLabel.Text = "Prism 11.0.0 已安装到 " + o.Destination;
        progressFill.Width = progressTrack.ClientSize.Width;
        statusLabel.Text = "所有内容在一个文件夹内；卸载器位于安装目录";
        studioBox.Enabled = screenBox.Enabled = pathBox.Enabled = browseBox.Enabled = false;
        try { Process.Start(new ProcessStartInfo("explorer.exe", "\"" + o.Destination + "\"") { UseShellExecute = true }); }
        catch { }
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        base.OnFormClosing(e);
        if (busy && e.CloseReason == CloseReason.UserClosing) e.Cancel = true;
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        if (disposing) { titleFont.Dispose(); bodyFont.Dispose(); smallFont.Dispose(); }
    }
}
