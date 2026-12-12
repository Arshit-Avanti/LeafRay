@echo off
setlocal
set "check="
if /i "%~1"=="-Check" set "check=-Check"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%~dp0Start-LeafRay.ps1" %check%
set "result=%ERRORLEVEL%"
if not "%result%"=="0" if not defined check (
    echo LeafRay could not start. Review the checks above and HANDOVER_V08.md.
    pause
)
exit /b %result%
