@echo off
setlocal
set "PYTHONUTF8=1"
set "PIP_CACHE_DIR=D:\LeafRayData\temp\pkg_cache\pip"
set "HF_HOME=D:\LeafRayData\temp\pkg_cache\hf"
set "TORCH_HOME=D:\LeafRayData\temp\pkg_cache\torch"
set "XDG_CACHE_HOME=D:\LeafRayData\temp\pkg_cache\xdg"
set "npm_config_cache=D:\LeafRayData\temp\pkg_cache\npm"
set "LEAFRAY_DATA_ROOT=D:\LeafRayData"
set "LEAFRAY_NODE_STACK_DIR=D:\LeafRayData\ag02\node_stack"
set "check="
if /i "%~1"=="-Check" set "check=-Check"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -WindowStyle Hidden -File "%~dp0Start-LeafRay.ps1" %check%
set "result=%ERRORLEVEL%"
if not "%result%"=="0" if not defined check (
    echo LeafRay could not start. Review the checks above and HANDOVER_V08.md.
    pause
)
exit /b %result%
