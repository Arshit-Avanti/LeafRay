"""Optional Windows CPU proof for short, single-shot landscape effects."""
from dataclasses import dataclass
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
            *, rim_rgb: bytes = b'') -> Matte:
    """Packed RGB24 and optional time-aligned straight RGBA layers, no file inputs."""
    if (type(width) is not int or type(height) is not int or not 128 <= width <= 640
            or not 72 <= height <= 360 or width * 9 != height * 16
            or any(type(x) is not bytes for x in (rgb, behind, front, rim_rgb)) or len(rim_rgb) not in (0, 3)):
        raise MatteRejected("FORMAT")
    size = width * height
    count, rest = divmod(len(rgb), size * 3)
    if (rest or not 1 <= count <= 60 or any(len(x) not in (0, count*size*4)
                                           for x in (behind, front))):
        raise MatteRejected("SIZE")
    started = time.perf_counter()
    header = struct.pack('<HHB???3s', width, height, count, bool(behind), bool(front), bool(rim_rgb), rim_rgb)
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
    offsets = range(0, count * stride, stride)
    alpha = b''.join(data[i:i+size] for i in offsets)
    output = b''.join(data[i+size:i+stride] for i in offsets) if stride != size else rgb
    return Matte(alpha, output, dict(frames=count, min_aligned_iou=iou if count > 1 else None,
                                     inference_s=inference, job_peak_commit_bytes=peak,
                                     elapsed_s=time.perf_counter() - started))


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
            with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, env=env, cwd=scratch,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                try:
                    child = win32api.OpenProcess(0x0101, False, proc.pid)
                    try:
                        win32job.AssignProcessToJobObject(job, child)
                    finally:
                        child.Close()
                    data, _ = proc.communicate(header + weights + rgb + behind + front, timeout=30)
                    peak = win32job.QueryInformationJobObject(job, info)['PeakJobMemoryUsed']
                    return proc.returncode, data, peak
                except BaseException:
                    win32job.TerminateJobObject(job, 1)
                    proc.kill()
                    raise
        finally:
            job.Close()
