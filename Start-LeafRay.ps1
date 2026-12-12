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
Push-Location -LiteralPath $PSScriptRoot
try {
    & $PythonInterpreter -B -m leafray_worker.setup_v08
    $result = $LASTEXITCODE
    if ($result -eq 0 -and -not $Check) {
        & $PythonInterpreter -B -m leafray_desktop --data-root $DataRoot
        $result = $LASTEXITCODE
    }
} finally {
    Pop-Location
}
exit $result
