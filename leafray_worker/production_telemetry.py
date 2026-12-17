"""Sample Windows working set and private commit for the production process tree."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from threading import Event, Lock, Thread
import time

import pywintypes
import win32api
import win32process


class _ProcessEntry(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("usage", wintypes.DWORD),
        ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
        ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
        ("parent", wintypes.DWORD), ("priority", wintypes.LONG),
        ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260),
    ]


_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_snapshot = _kernel.CreateToolhelp32Snapshot
_snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
_snapshot.restype = wintypes.HANDLE
_first = _kernel.Process32FirstW
_next = _kernel.Process32NextW
for _entry in (_first, _next):
    _entry.argtypes = (wintypes.HANDLE, ctypes.POINTER(_ProcessEntry))
    _entry.restype = wintypes.BOOL
_close = _kernel.CloseHandle
_close.argtypes = (wintypes.HANDLE,)
_close.restype = wintypes.BOOL


def _tree_memory() -> tuple[int, int, bool]:
    children: dict[int, list[int]] = {}
    handle = _snapshot(2, 0)  # TH32CS_SNAPPROCESS
    complete = handle != ctypes.c_void_p(-1).value
    if complete:
        try:
            entry = _ProcessEntry(size=ctypes.sizeof(_ProcessEntry))
            present = _first(handle, ctypes.byref(entry))
            complete = bool(present)
            while present:
                children.setdefault(entry.parent, []).append(entry.pid)
                present = _next(handle, ctypes.byref(entry))
        finally:
            _close(handle)

    rss = commit = 0
    pending = [os.getpid()]
    seen = set()
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ (GetProcessMemoryInfo).
            process = win32api.OpenProcess(0x410, False, pid)
            try:
                memory = win32process.GetProcessMemoryInfo(process)
            finally:
                process.Close()
            rss += memory["WorkingSetSize"]
            commit += memory["PagefileUsage"]
            pending.extend(children.get(pid, ()))
        except pywintypes.error:
            # A short-lived child may exit between the snapshot and the read.
            complete = False
    return rss, commit, complete


class ProductionTelemetry:
    STAGES = (
        "scouting_and_asr", "text_director_and_blueprint", "initial_render",
        "vision_critic_and_revision", "final_render_and_publication",
    )
    SAMPLE_INTERVAL = 0.25

    def __init__(self) -> None:
        self._lock = Lock()
        self._stop = Event()
        self._stage = 0
        self._started = time.monotonic()
        self._rows: dict[str, dict] = {}
        self._sample_locked()
        self._thread = Thread(target=self._sample_loop, daemon=True)
        self._thread.start()

    def _sample_locked(self) -> None:
        row = self._rows.setdefault(self.STAGES[self._stage], {})
        rss, commit, complete = _tree_memory()
        row["samples"] = row.get("samples", 0) + 1
        row["partial_samples"] = row.get("partial_samples", 0) + int(not complete)
        row["peak_rss_bytes"] = max(row.get("peak_rss_bytes", 0), rss)
        row["peak_commit_bytes"] = max(row.get("peak_commit_bytes", 0), commit)

    def _sample_loop(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                self._sample_locked()
            self._stop.wait(self.SAMPLE_INTERVAL)

    def advance(self, stage: int) -> None:
        now = time.monotonic()
        with self._lock:
            if stage <= self._stage:
                return
            self._finish_stage(now)
            self._stage = stage
            self._started = now
            self._sample_locked()

    def _finish_stage(self, now: float) -> None:
        row = self._rows.setdefault(self.STAGES[self._stage], {})
        row["wall_seconds"] = round(now - self._started, 3)

    def snapshot(self, *, published: bool = False) -> dict:
        now = time.monotonic()
        with self._lock:
            self._finish_stage(now)
            return {
                "memory_scope": "sampled_worker_process_tree",
                "sample_interval_seconds": self.SAMPLE_INTERVAL,
                "includes_local_publication": published,
                "stages": {stage: dict(self._rows.get(stage, {})) for stage in self.STAGES},
            }

    def close(self) -> None:
        self._stop.set()
        self._thread.join()
