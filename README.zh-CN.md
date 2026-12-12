# ACE Studio UFData 音高线导入插件

> 将 `.ufdata`（UtaFormatix Data v1）工程连同**完整音高线**一键导入 **ACE Studio** —— 零侵入不修改主程序、基于官方桥接 CLI、支持原生撤销，随时一键卸载还原。

English documentation: [README.md](README.md)

---

## 一、实现原理

最新版 ACE Studio 原生的 `.ufdata` 导入器（`UfDataIO`）仅解析音符、歌词、音素、速度与拍号，会忽略 `.ufdata` 中的 `pitch` 字段；而 ACE Studio 官方自带的本地控制桥接工具 `acestudio-cli.exe` 原生提供完整的工程控制能力。本插件按以下四步自动完成导入：

1. **创建演唱轨模板**（`track create --type sing`）：确保导入结果生成支持音高线的 `Sing` 片段，而非普通 `genericMidi` 片段；
2. **导入 `.ufdata` 工程**（`import file --track-index <N> [--with-tempo] [--with-time-signatures]`）：完整导入演唱轨、音符、歌词、音素、速度表与拍号；
3. **首音符精确对齐**（`clip note-content`）：读取新建片段首音符的局部位置并与 `.ufdata` 首音符 `tickOn` 自动对齐，消除 `measurePrefix` 或时间轴落点偏移；
4. **音高线解析、抽稀与分批写入**（`vocalpitch write`）：同时兼容 `isAbsolute: true`（`null` 断点与旧式 `0` 断点/重复时间戳）及 `isAbsolute: false`（相对半音偏移），采用 2 音分精度迭代 Douglas-Peucker 抽稀（保留 `MonotonicHermite` 锚点可编辑性），裁剪到片段可见区间 `[0, clipDur)`，并以每批 ≤ 500 点的桥接安全帧分批写入片段原生 `user` 音高图层。

**核心优势**：
- **零侵入、不修改 `ACE Studio.exe` 本体**：不破坏官方数字签名，不受 ACE Studio 版本更新影响；
- **原生撤销支持（`Ctrl+Z`）**：每次写入均在 ACE Studio 中生成标准 `Draw Pitch Curve` 撤销记录；
- **一键完全还原**：运行卸载脚本即可清理当前用户级右键菜单并还原安装前注册表状态。

---

## 二、运行环境

- Windows 10/11（x64）
- ACE Studio（已包含官方桥接命令行 `acestudio-cli.exe`，默认路径 `C:\Program Files\ACE Studio\acestudio-cli.exe`，也可通过环境变量 `ACE_STUDIO_CLI` 指定）
- Python 3.8+（仅依赖标准库，零第三方包；可通过环境变量 `ACE_UFDATA_PYTHON` 指定自定义 Python 路径）
- `.NET Framework 4.8`（Windows 10/11 系统自带，用于运行 `build.bat` 编译图形启动器）

---

## 三、快速开始与安装

```bat
:: 1. 编译轻量级 Windows 图形界面与拖放启动器
build.bat

:: 2. 安装到 %LOCALAPPDATA%\ACE-UFData-Pitch-Plugin 并注册 .ufdata 右键菜单（仅写入 HKCU，无需管理员权限）
install.bat

:: 如需安装到自定义目录：
install.bat "C:\Tools\ACE-UFData-Pitch-Plugin"

:: 3. 随时一键卸载并还原安装前注册表状态：
uninstall_restore.bat
```

---

## 四、使用方式

### 方式 1：资源管理器右键一键导入（推荐）
1. 在任意 `.ufdata` 文件上右键点击；
2. 选择 **「Import to ACE Studio (with Pitch)」**；
3. 插件会自动检测并连接本机 ACE Studio（若未打开则自动启动），将音符、歌词、速度/拍号及完整白色用户音高线直接导入当前工程。

### 方式 2：图形界面拖放导入
1. 双击运行 `AceUfdataPitchImporter.exe`；
2. 将 `.ufdata` 文件拖入窗口（或点击「浏览…」选择文件）；
3. 按需勾选「同时导入速度表」「同时导入拍号」，点击 **「导入到 ACE Studio（含音高线）」**。

### 方式 3：命令行调用
```powershell
python ace_ufdata_importer.py song.ufdata
# 可选参数：
#   --pos 4.1.0               指定导入到时间轴的起始位置
#   --no-tempo                不覆盖当前工程速度表
#   --no-time-signatures      不覆盖当前工程拍号
#   --cli <path>              自定义 acestudio-cli.exe 路径
#   --no-auto-launch          ACE Studio 未运行时不自动启动
#   --json                    以结构化 JSON 输出导入结果
```

---

## 五、开源协议

[MIT License](LICENSE)
