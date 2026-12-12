"""Operator-only Antigravity connectivity check over documented CLI interfaces."""

import asyncio
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
from tempfile import TemporaryDirectory

import pywintypes
import win32api
import win32job

from .errors import WorkerError, WorkerFailure
from .local_files import check_data_root, fingerprint, locked_reader

MODEL = "gemini-4-hydrogen-low"
AGY_SHA256 = "d9ed57ca40f41b2df6b063c47691c0bad0957f95b1cd8c633be6e463e90f6cd4"
MAX_STDOUT = 64 * 1024
CONTEXT_ENV = {
    "SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "USERPROFILE", "USERNAME", "USERDOMAIN",
    "APPDATA", "LOCALAPPDATA", "HOMEDRIVE", "HOMEPATH", "PROGRAMDATA", "PROGRAMFILES",
    "SYSTEMDRIVE", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "PROGRAMFILES(X86)",
}


async def _invoke(binary: Path, cwd: Path, args: list[str], time_limit: int) -> dict:
    environment = {key: value for key, value in os.environ.items() if key.upper() in CONTEXT_ENV}
    environment.update(TEMP=str(cwd), TMP=str(cwd))
    job = win32job.CreateJobObject(None, "")
    proc = None
    try:
        limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
        limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
        with locked_reader(binary) as handle:
            if await asyncio.to_thread(fingerprint, handle) != AGY_SHA256:
                raise WorkerError(WorkerFailure.DENIED)
            proc = await asyncio.create_subprocess_exec(
                str(binary), *args, cwd=cwd, env=environment, stdin=subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            child = win32api.OpenProcess(0x0101, False, proc.pid)
            try:
                win32job.AssignProcessToJobObject(job, child)
            finally:
                child.Close()
        async with asyncio.timeout(time_limit):
            data = bytearray()
            while chunk := await proc.stdout.read(8192):
                if len(data) + len(chunk) > MAX_STDOUT:
                    raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                data.extend(chunk)
            exit_code = await proc.wait()
        if not data:
            raise WorkerError(WorkerFailure.TASK_FAILED)
        result = json.loads(data)
        if not isinstance(result, dict) or exit_code or result.get("status") != "SUCCESS":
            diagnostics = str(result.get("error") or "") if isinstance(result, dict) else ""
            if re.search(r"quota|rate.limit|resource.exhausted", diagnostics, re.I):
                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
            if re.search(r"authenticat|sign.in|log.in", diagnostics, re.I):
                raise WorkerError(WorkerFailure.UNAUTHORIZED)
            raise WorkerError(WorkerFailure.TASK_FAILED)
        return result
    except TimeoutError:
        raise WorkerError(WorkerFailure.TASK_TIMEOUT) from None
    except (OSError, pywintypes.error, ValueError, RecursionError):
        raise WorkerError(WorkerFailure.TASK_FAILED) from None
    finally:
        job.Close()
        if proc is not None and proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()


def _has_included_quota(payload: dict) -> bool:
    try:
        groups = payload["command"]["data"]["groups"]
        for group in groups:
            if "Gemini 4 Hydrogen" not in group["description"]:
                continue
            windows = {b["window"]: b["remaining_fraction"] for b in group["buckets"]
                       if b["window"] in ("weekly", "5h")}
            if set(windows) == {"weekly", "5h"} and all(type(n) in (float, int) and 0 < n <= 1 for n in windows.values()):
                return True
        return False
    except (KeyError, TypeError, ValueError):
        return False


async def _request_included_text(scratch_root: Path, prompt: str, schema: dict) -> tuple[dict, int]:
    """Run one included call for the operator's static synthetic probes."""
    check_data_root(scratch_root)
    binary = Path(os.environ["LOCALAPPDATA"]) / "agy" / "bin" / "agy.exe"
    with TemporaryDirectory(dir=scratch_root, prefix="cx01-agy-") as temporary:
        work = Path(temporary)
        quota = await _invoke(binary, work, ["usage", "--json"], 18)
        if not _has_included_quota(quota):
            raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)

        settings = work / "settings.json"
        settings.write_text(json.dumps({
            "agentMode": "", "useG1Credits": False, "modelProvider": "",
            "toolPermission": "strict", "allowNonWorkspaceAccess": False, "historySize": 0,
            "trustedWorkspaces": [str(work)],
            "permissions": {"deny": [f"{tool}(*)" for tool in (
                "read_file", "write_file", "read_url", "execute_url", "command", "unsandboxed", "mcp",
            )]},
        }), encoding="utf-8")
        answer = await _invoke(binary, work, [
            "--settings", str(settings), "--disable-slash-commands", "--model", MODEL,
            "--effort", "low", "--print-timeout", "110s", "--output-format", "json",
            "--json-schema", json.dumps(schema), "--log-file", str(work / "runtime.log"),
            "--print", prompt,
        ], 125)
        raw = answer.get("structured_output", answer.get("response"))
        try:
            response = json.loads(raw) if isinstance(raw, str) else raw
        except (ValueError, RecursionError):
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
        usage = answer.get("usage")
        if (not isinstance(response, dict) or not isinstance(usage, dict)
                or type(usage.get("output_tokens")) is not int or usage["output_tokens"] <= 0):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        return response, usage["output_tokens"]


async def probe_included_antigravity(scratch_root: Path) -> dict:
    """Make one operator-authorized nonce request. No project metadata is sent."""
    nonce = "leafray-" + secrets.token_hex(8)
    schema = {"type": "object", "properties": {"nonce": {"type": "string", "enum": [nonce]}},
              "required": ["nonce"], "additionalProperties": False}
    response, tokens = await _request_included_text(
        scratch_root, f"Return exactly the required JSON object with nonce {nonce}. Use zero tools.", schema,
    )
    if response != {"nonce": nonce}:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    return {"model": MODEL, "nonce_verified": True, "included_quota": True, "output_tokens": tokens}
