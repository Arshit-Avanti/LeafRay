"""Laptop-aware resource policy, concurrency limits, and temporary directory ownership."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import threading

from .errors import WorkerError, WorkerFailure


def available_memory_bytes() -> int:
    """Query currently available physical RAM in bytes on Windows (or fallback)."""
    if os.name == "nt":
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return int(stat.ullAvailPhys)
    return 4 * 1024 * 1024 * 1024


@dataclass(frozen=True)
class ResourcePolicy:
    """Resource thresholds tuned for Intel Core Ultra 5 125H / 16 GiB RAM / D: storage."""

    max_heavy_jobs: int = 1
    max_light_jobs: int = 2
    min_free_disk_bytes: int = 1024 * 1024 * 1024  # 1 GiB minimum free on target volume
    min_available_ram_bytes: int = 1024 * 1024 * 1024  # 1 GiB minimum available RAM


class ResourceManager:
    """Enforces concurrency, disk, memory checks, and job temp directory ownership."""

    def __init__(self, temp_root: Path, policy: ResourcePolicy | None = None):
        self.temp_root = temp_root
        self.temp_root.mkdir(parents=True, exist_ok=True)
        self.policy = policy or ResourcePolicy()
        self._lock = threading.Lock()
        self._active_heavy = 0
        self._active_light = 0

    def check_capacity(self, resource_class: str) -> tuple[bool, str | None]:
        """Check whether a job of resource_class can start right now."""
        if resource_class not in ("light", "heavy"):
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        free_disk = shutil.disk_usage(self.temp_root).free
        if free_disk < self.policy.min_free_disk_bytes:
            return False, "INSUFFICIENT_DISK"
        avail_ram = available_memory_bytes()
        if avail_ram < self.policy.min_available_ram_bytes:
            return False, "INSUFFICIENT_RAM"
        with self._lock:
            if resource_class == "heavy" and self._active_heavy >= self.policy.max_heavy_jobs:
                return False, "HEAVY_SLOT_BUSY"
            if resource_class == "light" and self._active_light >= self.policy.max_light_jobs:
                return False, "LIGHT_SLOT_BUSY"
        return True, None

    def try_acquire(self, resource_class: str) -> bool:
        """Atomically check capacity and acquire a slot."""
        ok, _ = self.check_capacity(resource_class)
        if not ok:
            return False
        with self._lock:
            if resource_class == "heavy":
                if self._active_heavy >= self.policy.max_heavy_jobs:
                    return False
                self._active_heavy += 1
                return True
            if self._active_light >= self.policy.max_light_jobs:
                return False
            self._active_light += 1
            return True

    def release(self, resource_class: str) -> None:
        """Release a previously acquired slot."""
        with self._lock:
            if resource_class == "heavy" and self._active_heavy > 0:
                self._active_heavy -= 1
            elif resource_class == "light" and self._active_light > 0:
                self._active_light -= 1

    def active_counts(self) -> dict[str, int]:
        """Return current active heavy and light job counts."""
        with self._lock:
            return {"heavy": self._active_heavy, "light": self._active_light}

    def job_temp_dir(self, job_id: str) -> Path:
        """Return and create a job-owned temporary directory."""
        if not job_id or "/" in job_id or "\\" in job_id or ".." in job_id:
            raise WorkerError(WorkerFailure.INVALID_INPUT)
        path = self.temp_root / job_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def cleanup_job_temp(self, job_id: str) -> None:
        """Safely remove a job-owned temporary directory."""
        if not job_id or "/" in job_id or "\\" in job_id or ".." in job_id:
            return
        path = self.temp_root / job_id
        if path.exists() and path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
