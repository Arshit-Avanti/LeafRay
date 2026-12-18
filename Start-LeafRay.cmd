@echo off
setlocal
set "PYTHONUTF8=1"
set "TEMP=D:\LeafRayData\temp\runtime_tmp"
set "TMP=D:\LeafRayData\temp\runtime_tmp"
set "TMPDIR=D:\LeafRayData\temp\runtime_tmp"
set "PIP_CACHE_DIR=D:\LeafRayData\temp\pkg_cache\pip"
set "UV_CACHE_DIR=D:\LeafRayData\temp\pkg_cache\uv"
set "HF_HOME=D:\LeafRayData\temp\pkg_cache\hf"
set "HF_HUB_CACHE=D:\LeafRayData\temp\pkg_cache\hf\hub"
set "HUGGINGFACE_HUB_CACHE=D:\LeafRayData\temp\pkg_cache\hf\hub"
set "TORCH_HOME=D:\LeafRayData\temp\pkg_cache\torch"
set "XDG_CACHE_HOME=D:\LeafRayData\temp\pkg_cache\xdg"
set "npm_config_cache=D:\LeafRayData\temp\pkg_cache\npm"
set "MPLCONFIGDIR=D:\LeafRayData\temp\pkg_cache\matplotlib"
set "RAPIDOCR_CACHE_DIR=D:\LeafRayData\models\rapidocr"
set "HYPERFRAMES_CACHE_DIR=D:\LeafRayData\temp\pkg_cache\hyperframes"
set "PLAYWRIGHT_BROWSERS_PATH=D:\LeafRayData\temp\pkg_cache\playwright"
set "PUPPETEER_CACHE_DIR=D:\LeafRayData\temp\pkg_cache\puppeteer"
set "PUPPETEER_TMP_DIR=D:\LeafRayData\temp\browser_profile"
set "LEAFRAY_DATA_ROOT=D:\LeafRayData"
set "LEAFRAY_MODELS_DIR=D:\LeafRayData\models"
set "LEAFRAY_PROJECTS_DIR=D:\LeafRayData\projects"
set "LEAFRAY_OUTPUTS_DIR=D:\LeafRayData\outputs"
set "LEAFRAY_EXPORTS_DIR=D:\LeafRayData\exports"
set "LEAFRAY_LOGS_DIR=D:\LeafRayData\logs"
set "LEAFRAY_RUNTIME_TMP=D:\LeafRayData\temp\runtime_tmp"
set "LEAFRAY_BROWSER_PROFILE_DIR=D:\LeafRayData\temp\browser_profile"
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
