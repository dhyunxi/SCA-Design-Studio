@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
set "PSModulePath="
set "eng=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if defined PROCESSOR_ARCHITEW6432 set "eng=%SystemRoot%\SysNative\WindowsPowerShell\v1.0\powershell.exe"
"%eng%" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0..\environment\entry.ps1" start %*
set "rc=%errorlevel%"
if not defined SCA_TEAM_BATCH (
    if /i not "start"=="start" pause
    if /i "start"=="start" if not "%rc%"=="0" pause
)
exit /b %rc%
