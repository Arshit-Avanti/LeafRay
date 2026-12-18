param(
    [switch]$Check,
    [string]$PythonInterpreter = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe',
    [string]$DataRoot = 'D:\LeafRayData'
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $PythonInterpreter -PathType Leaf)) {
    throw "LeafRay's Python 3.12 environment is missing. See HANDOVER_V08.md for one-time setup."
}
$PythonInterpreter = (Resolve-Path -LiteralPath $PythonInterpreter).Path
$PythonW = Join-Path (Split-Path -Parent $PythonInterpreter) 'pythonw.exe'
$pkgCache = Join-Path $DataRoot 'temp\pkg_cache'
$runtimeTmp = Join-Path $DataRoot 'temp\runtime_tmp'
$browserProfile = Join-Path $DataRoot 'temp\browser_profile'
$modelsDir = Join-Path $DataRoot 'models'
$projectsDir = Join-Path $DataRoot 'projects'
$outputsDir = Join-Path $DataRoot 'outputs'
$exportsDir = Join-Path $DataRoot 'exports'
$logsDir = Join-Path $DataRoot 'logs'

@(
    $projectsDir,
    $outputsDir,
    $exportsDir,
    $logsDir,
    $modelsDir,
    (Join-Path $modelsDir 'rapidocr'),
    (Join-Path $modelsDir 'faster_whisper'),
    $runtimeTmp,
    $browserProfile,
    (Join-Path $browserProfile 'crashpad'),
    (Join-Path $browserProfile 'disk_cache'),
    (Join-Path $browserProfile 'env_home'),
    (Join-Path $pkgCache 'pip'),
    (Join-Path $pkgCache 'uv'),
    (Join-Path $pkgCache 'hf\hub'),
    (Join-Path $pkgCache 'torch'),
    (Join-Path $pkgCache 'xdg'),
    (Join-Path $pkgCache 'npm'),
    (Join-Path $pkgCache 'matplotlib'),
    (Join-Path $pkgCache 'hyperframes'),
    (Join-Path $pkgCache 'playwright'),
    (Join-Path $pkgCache 'puppeteer')
) | ForEach-Object { New-Item -ItemType Directory -Force -Path $_ | Out-Null }

$env:PYTHONUTF8 = '1'
$env:TEMP = $runtimeTmp
$env:TMP = $runtimeTmp
$env:TMPDIR = $runtimeTmp
$env:PIP_CACHE_DIR = Join-Path $pkgCache 'pip'
$env:UV_CACHE_DIR = Join-Path $pkgCache 'uv'
$env:HF_HOME = Join-Path $pkgCache 'hf'
$env:HF_HUB_CACHE = Join-Path $pkgCache 'hf\hub'
$env:HUGGINGFACE_HUB_CACHE = Join-Path $pkgCache 'hf\hub'
$env:TORCH_HOME = Join-Path $pkgCache 'torch'
$env:XDG_CACHE_HOME = Join-Path $pkgCache 'xdg'
$env:npm_config_cache = Join-Path $pkgCache 'npm'
$env:MPLCONFIGDIR = Join-Path $pkgCache 'matplotlib'
$env:RAPIDOCR_CACHE_DIR = Join-Path $modelsDir 'rapidocr'
$env:HYPERFRAMES_CACHE_DIR = Join-Path $pkgCache 'hyperframes'
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $pkgCache 'playwright'
$env:PUPPETEER_CACHE_DIR = Join-Path $pkgCache 'puppeteer'
$env:PUPPETEER_TMP_DIR = $browserProfile
$env:LEAFRAY_DATA_ROOT = $DataRoot
$env:LEAFRAY_MODELS_DIR = $modelsDir
$env:LEAFRAY_PROJECTS_DIR = $projectsDir
$env:LEAFRAY_OUTPUTS_DIR = $outputsDir
$env:LEAFRAY_EXPORTS_DIR = $exportsDir
$env:LEAFRAY_LOGS_DIR = $logsDir
$env:LEAFRAY_RUNTIME_TMP = $runtimeTmp
$env:LEAFRAY_BROWSER_PROFILE_DIR = $browserProfile
$env:LEAFRAY_NODE_STACK_DIR = Join-Path $DataRoot 'ag02\node_stack'

Push-Location -LiteralPath $PSScriptRoot
try {
    & $PythonInterpreter -E -s -B -m leafray_worker.setup_v08
    $result = $LASTEXITCODE
    if ($result -eq 0 -and -not $Check) {
        if (Test-Path -LiteralPath $PythonW -PathType Leaf) {
            Start-Process -FilePath $PythonW -ArgumentList @('-E', '-s', '-B', '-m', 'leafray_desktop', '--data-root', $DataRoot) -WorkingDirectory $PSScriptRoot
            $result = 0
        } else {
            & $PythonInterpreter -E -s -B -m leafray_desktop --data-root $DataRoot
            $result = $LASTEXITCODE
        }
    }
} finally {
    Pop-Location
}
exit $result
