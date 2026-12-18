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
$env:PYTHONUTF8 = '1'
$env:PIP_CACHE_DIR = Join-Path $pkgCache 'pip'
$env:HF_HOME = Join-Path $pkgCache 'hf'
$env:TORCH_HOME = Join-Path $pkgCache 'torch'
$env:XDG_CACHE_HOME = Join-Path $pkgCache 'xdg'
$env:npm_config_cache = Join-Path $pkgCache 'npm'
$env:LEAFRAY_DATA_ROOT = $DataRoot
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
