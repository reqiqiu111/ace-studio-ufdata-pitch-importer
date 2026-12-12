@echo off
setlocal
cd /d "%~dp0"

set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" (
    echo [ERROR] Missing .NET Framework 4.8 compiler: %CSC%
    exit /b 1
)

echo Building AceUfdataPitchImporter.exe ...
"%CSC%" /nologo /target:winexe /platform:x64 /optimize+ /warn:4 /utf8output /codepage:65001 /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /out:"%~dp0AceUfdataPitchImporter.exe" "%~dp0AceUfdataPitchImporter.cs"
if errorlevel 1 (
    echo [ERROR] Build failed.
    exit /b 1
)
echo Build succeeded: %~dp0AceUfdataPitchImporter.exe
exit /b 0
