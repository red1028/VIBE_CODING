@echo off
rem W-CONNECT DEMO MODE launcher for Windows (cmd only, no PowerShell).
rem   start-demo.cmd            run
rem   start-demo.cmd --reset    reset demo data, then run
rem   start-demo.cmd --check    install and check only
rem Portable package: uses bundled python\python.exe (no Python install needed).
rem Keep this file ASCII-only: cmd.exe misreads multibyte (UTF-8) text in batch files.
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
if exist "python\python.exe" (
  "python\python.exe" scripts\demo.py %*
  exit /b %errorlevel%
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3.12 scripts\demo.py %*
) else (
  python scripts\demo.py %*
)
exit /b %errorlevel%
