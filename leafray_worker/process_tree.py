"""Start a Windows subprocess with its descendants owned by one worker job."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import ctypes as ct
from ctypes import wintypes as wt

import win32api
import win32job
import win32process


class _ThreadEntry(ct.Structure):
    _fields_ = [(name, wt.DWORD) for name in (
        "size", "usage", "tid", "owner", "priority", "delta", "flags",
    )]


def resume_suspended_process(pid: int) -> None:
    """Resume the single thread of a process created with CREATE_SUSPENDED."""
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(4, 0)
    if snapshot == wt.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        entry = _ThreadEntry(ct.sizeof(_ThreadEntry))
        threads = []
        advance = kernel.Thread32First
        while advance(wt.HANDLE(snapshot), ct.byref(entry)):
            if entry.owner == pid:
                threads.append(entry.tid)
            advance = kernel.Thread32Next
        if ct.get_last_error() != 18 or len(threads) != 1:
            raise RuntimeError("Could not identify the suspended startup thread")
    finally:
        win32api.CloseHandle(snapshot)
    thread = win32api.OpenThread(0x0802, False, threads[0])
    try:
        if (kernel.GetProcessIdOfThread(wt.HANDLE(int(thread))) != pid
                or win32process.ResumeThread(thread) != 1):
            raise RuntimeError("Could not resume the suspended startup thread")
    finally:
        thread.Close()


@asynccontextmanager
async def owned_process_tree(*args: str, creationflags: int = 0, **kwargs):
    """Attach before the venv launcher can spawn Python or a model process."""
    job = win32job.CreateJobObject(None, "")
    proc = None
    try:
        kind = win32job.JobObjectExtendedLimitInformation
        limits = win32job.QueryInformationJobObject(job, kind)
        limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job, kind, limits)
        proc = await asyncio.create_subprocess_exec(*args, creationflags=creationflags | 4, **kwargs)
        child = win32api.OpenProcess(0x0101, False, proc.pid)
        try:
            win32job.AssignProcessToJobObject(job, child)
        finally:
            child.Close()
        resume_suspended_process(proc.pid)
        yield proc
    finally:
        job.Close()
        if proc is not None and proc.returncode is None:
            try:
                proc.kill()  # Also cover a launcher that could not be assigned.
            except ProcessLookupError:
                pass
            await proc.wait()
