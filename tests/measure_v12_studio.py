"""Run the synthetic Studio test from AG02 and sample only its process tree."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

import psutil


def measure():
    base = Path(r'D:\LeafRayData\temp\v12')
    out = Path(tempfile.mkdtemp(prefix='bench-', dir=base))
    print(out, flush=True)
    env = dict(os.environ, TEMP=str(base), TMP=str(base), PYTHONUTF8='1',
               QT_QPA_PLATFORM='offscreen', LEAFRAY_V12_STUDIO='1', LEAFRAY_LOCAL_VISION='0')
    exe = base.parent / 'stage00c/.venv/Scripts/python.exe'
    cmd = [str(exe), '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_v12_studio.py']
    start = time.monotonic()
    peak = count = 0
    with (out/'studio.log').open('xb') as log, (out/'samples.csv').open('x') as samples:
        print('elapsed_s,tree_rss_bytes', file=samples)
        with subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=env,
                              creationflags=subprocess.CREATE_NO_WINDOW) as worker:
            root = psutil.Process(worker.pid)
            while worker.poll() is None:
                total = 0
                try:
                    for child in [root, *root.children(recursive=True)]:
                        try:
                            total += child.memory_info().rss
                        except psutil.Error:
                            continue
                except psutil.Error:
                    time.sleep(.75)
                    continue
                count += 1
                peak = max(peak, total)
                print(round(time.monotonic()-start, 2), total, sep=',', file=samples, flush=True)
                time.sleep(.75)
    result = dict(peak_sampled_tree_rss_bytes=peak, samples=count, exit_code=worker.returncode,
                  elapsed_s=round(time.monotonic()-start, 2))
    (out/'metrics.json').write_text(json.dumps(result, indent=2))
    print(result)
    return worker.returncode


if __name__ == '__main__':
    raise SystemExit(measure())
