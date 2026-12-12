@echo off
setlocal
chcp 65001 >nul

set "INSTALL_DIR=%~1"
if "%INSTALL_DIR%"=="" set "INSTALL_DIR=%~dp0"
if "%INSTALL_DIR:~-1%"=="\" set "INSTALL_DIR=%INSTALL_DIR:~0,-1%"

set "REG_KEY=HKCU\Software\Classes\SystemFileAssociations\.ufdata\shell\ImportToAceWithPitch"
set "BACKUP_REG=%INSTALL_DIR%\backup_hkcu_ufdata.reg"

echo Removing Explorer context menu entry...
reg delete "%REG_KEY%" /f >nul 2>&1

if exist "%BACKUP_REG%" (
    echo Restoring pre-install HKCU registry backup...
    reg import "%BACKUP_REG%" >nul 2>&1
)

echo [OK] Restored to original state. ACE Studio binaries were never modified.
echo You may now delete the plugin folder if desired: %INSTALL_DIR%
exit /b 0
