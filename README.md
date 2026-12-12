# ACE Studio UFData Pitch Importer

> Import `.ufdata` (UtaFormatix Data v1) projects into **ACE Studio** with **full pitch curves** preserved — zero binary patching, 100% official bridge CLI, native Undo support, and one-click uninstall/restore.

中文详细文档请见 [README.zh-CN.md](README.zh-CN.md)。

## Why?

ACE Studio's built-in `.ufdata` importer imports notes, lyrics, syllables, tempos, and time signatures, but ignores the `pitch` field. This companion plugin uses ACE Studio's official local bridge CLI (`acestudio-cli.exe`) to:

1. Create a `Sing` vocal track as the import template (`track create --type sing`) so imported clips are Sing clips (not `genericMidi`).
2. Import the `.ufdata` file (`import file --track-index <N> [--with-tempo] [--with-time-signatures]`).
3. Align pitch ticks to each imported clip's exact local origin via `clip note-content` (zero tick drift across `measurePrefix` or placement offsets).
4. Parse both `isAbsolute: true` (`null` or legacy `0` break markers) and `isAbsolute: false` (relative semitone offsets) pitch curves, apply 2-cent Douglas-Peucker simplification (preserving `MonotonicHermite` anchor editability), clip to `[0, clipDur)`, and write in bridge-safe batches (<= 500 points per RPC) via `vocalpitch write`.

## Features

- **Zero modification to ACE Studio binaries** — does not touch `ACE Studio.exe` or break code signatures/updates.
- **Native Undo (`Ctrl+Z`)** — every pitch write lands as a standard `Draw Pitch Curve` undo entry.
- **Three ways to use**:
  - **Explorer Right-Click Menu** (`HKCU` only, no admin required): right-click any `.ufdata` -> `Import to ACE Studio (with Pitch)`.
  - **Windows Drag-and-Drop GUI**: double-click `AceUfdataPitchImporter.exe` and drop `.ufdata` files.
  - **Command Line**: `python ace_ufdata_importer.py song.ufdata`
- **One-click Restore**: run `uninstall_restore.bat` to remove the context menu and restore any pre-install registry state.

## Requirements

- Windows 10/11 (x64)
- ACE Studio (with `acestudio-cli.exe` available, default `C:\Program Files\ACE Studio\acestudio-cli.exe` or `ACE_STUDIO_CLI` env var)
- Python 3.8+ (standard library only, zero third-party packages; override path via `ACE_UFDATA_PYTHON` env var if needed)
- `.NET Framework 4.8` (built into Windows 10/11) to compile `AceUfdataPitchImporter.exe` via `build.bat`

## Quick Start

```bat
:: 1. Build the lightweight Windows GUI launcher
build.bat

:: 2. Install to %LOCALAPPDATA%\ACE-UFData-Pitch-Plugin and register .ufdata right-click menu
install.bat

:: Or install to a custom folder:
install.bat "C:\Tools\ACE-UFData-Pitch-Plugin"

:: 3. Uninstall and restore original registry state at any time:
uninstall_restore.bat
```

## CLI Usage

```powershell
python ace_ufdata_importer.py song.ufdata
# Options:
#   --pos 4.1.0               Timeline start position
#   --no-tempo                Do not overwrite project tempo map
#   --no-time-signatures      Do not overwrite project time signatures
#   --cli <path>              Custom path to acestudio-cli.exe
#   --no-auto-launch          Do not auto-launch ACE Studio if closed
#   --json                    Output structured JSON result
```

## License

[MIT](LICENSE)
