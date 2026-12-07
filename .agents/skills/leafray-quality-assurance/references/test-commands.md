# LeafRay Test & Validation Commands

## Full Regression Suite + Dependency Check
```powershell
$stageTemp = 'D:\LeafRayData\temp\stage00c'
$env:TEMP = $stageTemp
$env:TMP = $stageTemp
$python = Join-Path $stageTemp '.venv\Scripts\python.exe'
& $python -B -m unittest discover -s tests -v
& $python -m pip check
```

## Worker CLI Smoke & Backup Verification
```powershell
$python = 'D:\LeafRayData\temp\stage00c\.venv\Scripts\python.exe'
& $python leafray_worker_cli.py --data-root D:\LeafRayData health
```

## Notes
- `test_symlink` in `tests/test_mcp.py` expects Windows `SeCreateSymbolicLinkPrivilege`; when absent (`WinError 1314`), it skips cleanly. Junction and hard-link rejection tests (`test_junction`, `test_hardlink`) must pass on Windows.
- Always close `sqlite3.Connection` handles with `contextlib.closing(...)` before cleaning up temporary directories on Windows.
