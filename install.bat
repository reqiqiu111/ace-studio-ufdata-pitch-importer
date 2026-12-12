@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "INSTALL_DIR=%~1"
if "%INSTALL_DIR%"=="" set "INSTALL_DIR=%LOCALAPPDATA%\ACE-UFData-Pitch-Plugin"

if not exist "%~dp0AceUfdataPitchImporter.exe" (
    call "%~dp0build.bat"
    if errorlevel 1 exit /b 1
)

if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"
copy /y "%~dp0ace_ufdata_importer.py" "%INSTALL_DIR%\ace_ufdata_importer.py" >nul
copy /y "%~dp0AceUfdataPitchImporter.exe" "%INSTALL_DIR%\AceUfdataPitchImporter.exe" >nul
copy /y "%~dp0uninstall_restore.bat" "%INSTALL_DIR%\uninstall_restore.bat" >nul
copy /y "%~dp0README.zh-CN.md" "%INSTALL_DIR%\README.zh-CN.md" >nul

set "REG_KEY=HKCU\Software\Classes\SystemFileAssociations\.ufdata\shell\ImportToAceWithPitch"
set "BACKUP_REG=%INSTALL_DIR%\backup_hkcu_ufdata.reg"
if not exist "%BACKUP_REG%" (
    reg query "%REG_KEY%" >nul 2>&1
    if not errorlevel 1 (
        reg export "%REG_KEY%" "%BACKUP_REG%" /y >nul 2>&1
    )
)

reg add "%REG_KEY%" /ve /d "Import to ACE Studio (with Pitch)" /f >nul
reg add "%REG_KEY%\command" /ve /d "\"%INSTALL_DIR%\AceUfdataPitchImporter.exe\" \"%%1\"" /f >nul

echo [OK] Installed to: %INSTALL_DIR%
echo [OK] Explorer context menu registered for .ufdata (HKCU only; ACE Studio binary untouched).
echo [OK] To uninstall and restore original state, run: %INSTALL_DIR%\uninstall_restore.bat
exit /b 0
