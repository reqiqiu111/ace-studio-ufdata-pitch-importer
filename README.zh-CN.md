# ACE Studio UFData 音高线导入插件

## 一、实现原理

最新版 ACE Studio 原生的 `.ufdata` 导入器（`UfDataIO`）仅解析音符、歌词、音素、速度与拍号，会忽略 `.ufdata` 中的 `pitch` 字段；而 ACE Studio 官方自带的本地控制桥接工具 `acestudio-cli.exe` 原生提供：
1. `import file`：将 `.ufdata` 中的演唱轨、音符、歌词、音素、速度表与拍号导入当前工程，并返回每个新建演唱片段的 `clipUuid`；
2. `clip note-content`：读取每个新建片段的首音符片段内局部位置（`pos`），与 `.ufdata` 首音符 `tickOn` 自动对齐，消除前置小节（`measurePrefix`）或时间轴落点偏移；
3. `vocalpitch write`：将 `.ufdata` 中的音高曲线（同时兼容 `isAbsolute: true` 的 `null` / 旧式 `0` 断点以及 `isAbsolute: false` 的相对半音偏移）转换为 ACE Studio 原生 `[[tick, semitones], ..., [tick, null]]` 单调 Hermite 锚点序列并写入片段的 `user` 音高图层。

**优势**：
- **零侵入、不修改 `ACE Studio.exe` 本体**：不破坏官方数字签名，不受 ACE Studio 版本更新影响；
- **原生撤销支持**：每次写入都会在 ACE Studio 中生成标准 `Draw Pitch Curve` 撤销记录，随时可 `Ctrl+Z`；
- **一键完全还原**：卸载脚本会清理右键菜单并还原安装前注册表状态。

---

## 二、使用方式

### 方式 1：右键菜单一键导入（推荐）
1. 在 Windows 资源管理器中右键点击任意 `.ufdata` 文件；
2. 选择 **「使用 ACE Studio 导入（含音高线）」**；
3. 插件会自动检测并连接本机 ACE Studio（若未打开则自动启动），将音符、歌词、速度/拍号及完整音高线直接导入当前工程并立即显示在钢琴卷帘中。

### 方式 2：图形界面拖放导入
1. 双击运行 `AceUfdataPitchImporter.exe`；
2. 将 `.ufdata` 文件直接拖入窗口（或点击「浏览…」选择文件）；
3. 按需勾选「同时导入速度表」「同时导入拍号」，点击 **「导入到 ACE Studio（含音高线）」**。

### 方式 3：命令行调用
```powershell
python ace_ufdata_importer.py song.ufdata
# 可选参数：
#   --pos 4.1.0               指定导入起始位置
#   --no-tempo                不覆盖当前工程速度表
#   --no-time-signatures      不覆盖当前工程拍号
#   --cli "C:\Program Files\ACE Studio\acestudio-cli.exe"
#   --json                    以 JSON 格式输出结果
```

---

## 三、从源码构建与安装

1. 双击或运行 `build.bat`（使用 Windows 自带 `.NET Framework 4.8` 编译 `AceUfdataPitchImporter.exe`，零外部依赖）；
2. 运行 `install.bat` 安装插件并注册当前用户级（`HKCU`）`.ufdata` 右键菜单；
3. 如需恢复为原版，运行安装目录下的 `uninstall_restore.bat` 即可清除右键菜单并恢复安装前状态。
