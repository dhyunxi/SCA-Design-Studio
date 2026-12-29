@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PSModulePath="
set "eng=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if defined PROCESSOR_ARCHITEW6432 set "eng=%SystemRoot%\SysNative\WindowsPowerShell\v1.0\powershell.exe"
"%eng%" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0environment\entry.ps1" replay %*
set "rc=%errorlevel%"
if not defined SCA_TEAM_BATCH (
    if /i not "replay"=="start" pause
    if /i "replay"=="start" if not "%rc%"=="0" pause
)
exit /b %rc%
