using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

internal sealed class ImporterForm : Form
{
    private readonly TextBox _pathBox;
    private readonly CheckBox _tempoCheck;
    private readonly CheckBox _meterCheck;
    private readonly Button _browseButton;
    private readonly Button _importButton;
    private readonly TextBox _logBox;

    public ImporterForm(string initialPath)
    {
        Text = "ACE Studio UFData 音高线导入插件";
        Size = new Size(640, 420);
        MinimumSize = new Size(560, 360);
        StartPosition = FormStartPosition.CenterScreen;
        AllowDrop = true;
        Font = new Font("Microsoft YaHei UI", 9.5f);

        var tipLabel = new Label
        {
            Text = "选择或拖入 .ufdata 文件，将自动通过 ACE Studio 官方桥接导入音符、歌词与完整音高线：",
            AutoSize = false,
            Location = new Point(16, 14),
            Size = new Size(590, 24),
            Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
        };

        _pathBox = new TextBox
        {
            Location = new Point(16, 44),
            Size = new Size(490, 26),
            Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
            Text = initialPath ?? string.Empty,
        };

        _browseButton = new Button
        {
            Text = "浏览…",
            Location = new Point(514, 43),
            Size = new Size(92, 28),
            Anchor = AnchorStyles.Top | AnchorStyles.Right,
        };
        _browseButton.Click += OnBrowseClicked;

        _tempoCheck = new CheckBox
        {
            Text = "同时导入速度表 (Tempo)",
            Checked = true,
            AutoSize = true,
            Location = new Point(16, 82),
        };

        _meterCheck = new CheckBox
        {
            Text = "同时导入拍号 (Time Signatures)",
            Checked = true,
            AutoSize = true,
            Location = new Point(220, 82),
        };

        _importButton = new Button
        {
            Text = "导入到 ACE Studio（含音高线）",
            Location = new Point(16, 114),
            Size = new Size(590, 34),
            Anchor = AnchorStyles.Top | AnchorStyles.Left | AnchorStyles.Right,
        };
        _importButton.Click += OnImportClicked;

        _logBox = new TextBox
        {
            Location = new Point(16, 158),
            Size = new Size(590, 206),
            Multiline = true,
            ReadOnly = true,
            ScrollBars = ScrollBars.Vertical,
            Anchor = AnchorStyles.Top | AnchorStyles.Bottom | AnchorStyles.Left | AnchorStyles.Right,
            Font = new Font("Consolas", 9.0f),
        };

        Controls.Add(tipLabel);
        Controls.Add(_pathBox);
        Controls.Add(_browseButton);
        Controls.Add(_tempoCheck);
        Controls.Add(_meterCheck);
        Controls.Add(_importButton);
        Controls.Add(_logBox);

        DragEnter += OnDragEnter;
        DragDrop += OnDragDrop;

        if (!string.IsNullOrEmpty(initialPath))
        {
            Shown += delegate { StartImport(); };
        }
    }

    private void OnDragEnter(object sender, DragEventArgs e)
    {
        if (e.Data != null && e.Data.GetDataPresent(DataFormats.FileDrop))
        {
            e.Effect = DragDropEffects.Copy;
        }
    }

    private void OnDragDrop(object sender, DragEventArgs e)
    {
        if (e.Data == null || !e.Data.GetDataPresent(DataFormats.FileDrop)) return;
        var files = e.Data.GetData(DataFormats.FileDrop) as string[];
        if (files != null && files.Length > 0)
        {
            _pathBox.Text = files[0];
        }
    }

    private void OnBrowseClicked(object sender, EventArgs e)
    {
        using (var dlg = new OpenFileDialog())
        {
            dlg.Filter = "UtaFormatix Data (*.ufdata)|*.ufdata|所有文件 (*.*)|*.*";
            dlg.Title = "选择要导入 ACE Studio 的 UFData 文件";
            if (dlg.ShowDialog(this) == DialogResult.OK)
            {
                _pathBox.Text = dlg.FileName;
            }
        }
    }

    private void OnImportClicked(object sender, EventArgs e)
    {
        StartImport();
    }

    private void AppendLog(string text)
    {
        if (InvokeRequired)
        {
            BeginInvoke(new Action<string>(AppendLog), text);
            return;
        }
        _logBox.AppendText(text + Environment.NewLine);
    }

    private static string FindPythonExecutable(string baseDir)
    {
        string localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string[] candidates = new[]
        {
            Environment.GetEnvironmentVariable("ACE_UFDATA_PYTHON"),
            Path.Combine(baseDir, "python", "python.exe"),
            Path.Combine(baseDir, "..", "VWA", "dependencies", "vocal2midi", "python", "python.exe"),
            Path.Combine(baseDir, "..", "..", "dependencies", "vocal2midi", "python", "python.exe"),
            string.IsNullOrEmpty(localAppData) ? null : Path.Combine(localAppData, "VWA", "dependencies", "vocal2midi", "python", "python.exe"),
        };
        foreach (var cand in candidates)
        {
            if (!string.IsNullOrEmpty(cand))
            {
                string full = Path.GetFullPath(cand);
                if (File.Exists(full)) return full;
            }
        }
        return "python.exe";
    }

    private static string Quote(string value)
    {
        return "\"" + (value ?? string.Empty).Replace("\"", "\\\"") + "\"";
    }

    private async void StartImport()
    {
        string ufPath = (_pathBox.Text ?? string.Empty).Trim().Trim('"');
        if (string.IsNullOrEmpty(ufPath) || !File.Exists(ufPath))
        {
            MessageBox.Show(this, "请选择有效的 .ufdata 文件。", "提示", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }

        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string scriptPath = Path.Combine(baseDir, "ace_ufdata_importer.py");
        if (!File.Exists(scriptPath))
        {
            MessageBox.Show(this, "缺少核心脚本 ace_ufdata_importer.py，请重新安装插件。", "错误", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }

        string pythonExe = FindPythonExecutable(baseDir);
        var args = new StringBuilder();
        args.Append("-B -u ").Append(Quote(scriptPath)).Append(' ').Append(Quote(ufPath));
        if (!_tempoCheck.Checked) args.Append(" --no-tempo");
        if (!_meterCheck.Checked) args.Append(" --no-time-signatures");

        _importButton.Enabled = false;
        _browseButton.Enabled = false;
        _logBox.Clear();
        AppendLog("启动导入：" + ufPath);

        int exitCode = -1;
        try
        {
            exitCode = await Task.Run(delegate
            {
                var psi = new ProcessStartInfo
                {
                    FileName = pythonExe,
                    Arguments = args.ToString(),
                    WorkingDirectory = baseDir,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    StandardOutputEncoding = Encoding.UTF8,
                    StandardErrorEncoding = Encoding.UTF8,
                };
                psi.EnvironmentVariables["PYTHONUTF8"] = "1";
                using (var proc = new Process { StartInfo = psi })
                {
                    proc.OutputDataReceived += delegate(object s, DataReceivedEventArgs ev)
                    {
                        if (ev.Data != null) AppendLog(ev.Data);
                    };
                    proc.ErrorDataReceived += delegate(object s, DataReceivedEventArgs ev)
                    {
                        if (ev.Data != null) AppendLog("[ERR] " + ev.Data);
                    };
                    proc.Start();
                    proc.BeginOutputReadLine();
                    proc.BeginErrorReadLine();
                    proc.WaitForExit();
                    return proc.ExitCode;
                }
            });
        }
        catch (Exception ex)
        {
            AppendLog("[ERR] 无法启动 Python 进程：" + ex.Message);
        }
        finally
        {
            _importButton.Enabled = true;
            _browseButton.Enabled = true;
        }

        if (exitCode == 0)
        {
            AppendLog("完成！请切回 ACE Studio 查看已导入的音符与白色用户音高线（支持 Ctrl+Z 撤销）。");
        }
        else
        {
            AppendLog("导入失败（退出码 " + exitCode + "）。请确认 ACE Studio 已安装并可正常启动。");
        }
    }

    [STAThread]
    private static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string initial = (args != null && args.Length > 0) ? args[0] : string.Empty;
        Application.Run(new ImporterForm(initial));
    }
}
