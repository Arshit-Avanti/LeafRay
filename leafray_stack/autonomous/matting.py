"""Optional Windows CPU proof for short landscape effects on approved fixtures."""
from dataclasses import dataclass
import math
from pathlib import Path
import os
import struct
import subprocess
import time

from leafray_stack.engines.python import PY_ENV_PYTHON

MODEL_SHA = "490e9ea734313e0de10fa0cd9e3c6133e36ea4db2b7a49bde9ef019f72796b8e"
DLL_SHA = "aa8e6c1b618c30cd3a6ad584dee1b2f2c99c3f3025d683bada36e1566d9092b7"
LAUNCHER_SHA = "0b471133e110cfb53a061cad528ce8e517d7b9ac41a0a396c39ad795a487fc14"


class MatteRejected(RuntimeError):
    """Keep the clean original for the entire window."""


@dataclass(frozen=True)
class Matte:
    alpha: bytes
    rgb: bytes
    metrics: dict


def segment(rgb: bytes, width: int, height: int, behind: bytes = b'', front: bytes = b'',
            *, rim_rgb: bytes = b'', cuts: tuple[int, ...] = ()) -> Matte:
    """Packed RGB24, aligned straight RGBA layers and zero-based starts of new shots."""
    if (type(width) is not int or type(height) is not int or not 128 <= width <= 640
            or not 72 <= height <= 360 or width * 9 != height * 16
            or any(type(x) is not bytes for x in (rgb, behind, front, rim_rgb)) or len(rim_rgb) not in (0, 3)):
        raise MatteRejected("FORMAT")
    size = width * height
    count, rest = divmod(len(rgb), size * 3)
    if (rest or not 1 <= count <= 60 or any(len(x) not in (0, count*size*4)
                                           for x in (behind, front))):
        raise MatteRejected("SIZE")
    if (type(cuts) is not tuple or len(cuts) >= count
            or any(type(i) is not int or not 0 < i < count for i in cuts)
            or tuple(sorted(set(cuts))) != cuts):
        raise MatteRejected("CUTS")
    started = time.perf_counter()
    header = struct.pack('<HHB???3sQ', width, height, count, bool(behind), bool(front),
                         bool(rim_rgb), rim_rgb, sum(1 << i for i in cuts))
    try:
        from .local_inference import _slot
        with _slot('matte') as (scratch, _):
            code, data, peak = _invoke(header, rgb, behind, front, scratch)
    except Exception:
        raise MatteRejected("UNAVAILABLE") from None
    stride = size * (4 if behind or front or rim_rgb else 1)
    if code == 3:
        raise MatteRejected("UNSTABLE")
    if code or len(data) != count * stride + 16:
        raise MatteRejected("RUNTIME")
    iou, inference = struct.unpack('<dd', data[-16:])
    if not .82 <= iou <= 1 or not math.isfinite(inference) or not 0 <= inference <= 30:
        raise MatteRejected("RUNTIME")
    offsets = range(0, count * stride, stride)
    alpha = b''.join(data[i:i+size] for i in offsets)
    output = b''.join(data[i+size:i+stride] for i in offsets) if stride != size else rgb
    return Matte(alpha, output, dict(frames=count, shot_resets=len(cuts),
                                     min_aligned_iou=iou if count > len(cuts) + 1 else None,
                                     inference_s=inference, job_peak_commit_bytes=peak,
                                     elapsed_s=time.perf_counter() - started))


def _resume_launcher(pid):
    """Popen closes the primary thread handle. Find and verify the suspended thread."""
    import ctypes as ct
    from ctypes import wintypes as wt
    import win32api
    import win32process

    class ThreadEntry(ct.Structure):
        _fields_ = [(name, wt.DWORD) for name in (
            "size", "usage", "tid", "owner", "priority", "delta", "flags")]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wt.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(4, 0)  # TH32CS_SNAPTHREAD
    if snapshot == wt.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        entry = ThreadEntry(ct.sizeof(ThreadEntry))
        rows = []
        advance = kernel.Thread32First
        while advance(wt.HANDLE(snapshot), ct.byref(entry)):
            if entry.owner == pid:
                rows.append(entry.tid)
            advance = kernel.Thread32Next
        if ct.get_last_error() != 18 or len(rows) != 1:  # ERROR_NO_MORE_FILES
            raise MatteRejected("LAUNCH")
    finally:
        win32api.CloseHandle(snapshot)
    thread = win32api.OpenThread(0x0802, False, rows[0])  # query limited + resume
    try:
        if (kernel.GetProcessIdOfThread(wt.HANDLE(int(thread))) != pid
                or win32process.ResumeThread(thread) != 1):
            raise MatteRejected("LAUNCH")
    finally:
        thread.Close()


def _invoke(header, rgb, behind, front, scratch):
    import win32api
    import win32job
    from leafray_worker.local_files import DATA_ROOT, locked_reader, fingerprint

    dll = Path(__file__).resolve().parents[2] / '.venv/matte/mediapipe/tasks/c/libmediapipe.dll'
    with locked_reader(DATA_ROOT / 'models/selfie_segmenter_landscape.tflite') as model:
        if os.fstat(model.fileno()).st_size != 250177 or fingerprint(model) != MODEL_SHA:
            raise MatteRejected("MODEL")
        weights = model.read()
    env = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR')}
    env.update(MPLBACKEND='Agg', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='2',
               TEMP=str(scratch), TMP=str(scratch), MPLCONFIGDIR=str(scratch))
    with locked_reader(PY_ENV_PYTHON) as exe, locked_reader(dll) as native:
        if fingerprint(exe) != LAUNCHER_SHA or fingerprint(native) != DLL_SHA:
            raise MatteRejected("RUNTIME")
        job = win32job.CreateJobObject(None, "")
        try:
            info = win32job.JobObjectExtendedLimitInformation
            limits = win32job.QueryInformationJobObject(job, info)
            limits["BasicLimitInformation"].update(
                ActiveProcessLimit=2,  # venv launcher + interpreter
                PerJobUserTimeLimit=300_000_000,
                LimitFlags=(win32job.JOB_OBJECT_LIMIT_ACTIVE_PROCESS
                            | win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                            | win32job.JOB_OBJECT_LIMIT_JOB_MEMORY
                            | win32job.JOB_OBJECT_LIMIT_JOB_TIME))
            limits["JobMemoryLimit"] = 768 << 20
            win32job.SetInformationJobObject(job, info, limits)
            cmd = [str(PY_ENV_PYTHON), '-I', '-B', str(Path(__file__).with_name('_matte_cpu.py'))]
            # Attach before the venv launcher can spawn its Python interpreter.
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=env, cwd=scratch,
                                  creationflags=subprocess.CREATE_NO_WINDOW | 4) as proc:  # CREATE_SUSPENDED
                try:
                    child = win32api.OpenProcess(0x0101, False, proc.pid)
                    try:
                        win32job.AssignProcessToJobObject(job, child)
                    finally:
                        child.Close()
                    _resume_launcher(proc.pid)
                    data, _ = proc.communicate(header + weights + rgb + behind + front, timeout=30)
                    peak = win32job.QueryInformationJobObject(job, info)['PeakJobMemoryUsed']
                    return proc.returncode, data, peak
                except BaseException:
                    win32job.TerminateJobObject(job, 1)
                    proc.kill()
                    raise
        finally:
            job.Close()
