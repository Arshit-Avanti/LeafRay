"""Fixed synthetic BGRA probe through the worker's pinned AppContainer only."""
import asyncio
import io
import json
import tempfile

from leafray_worker.decoder import run_codec_multi
from leafray_worker.errors import WorkerError


async def composite(qsv):
    base = ["-v", "error", "-nostdin", "-filter_complex_threads", "1"]
    if qsv:
        base += ["-init_hw_device", "qsv=hw", "-filter_hw_device", "hw"]
    base += ["-protocol_whitelist", "pipe", "-f", "rawvideo", "-pix_fmt", "bgra",
             "-video_size", "128x64", "-framerate", "30", "-i", "pipe:0"]
    graph = "color=c=blue:s=128x64:r=30:d=0.1"
    if qsv:
        graph += (",format=nv12,hwupload=extra_hw_frames=8[bg];"
                  "[0:v]format=bgra,hwupload=extra_hw_frames=8[fg];"
                  "[bg][fg]overlay_qsv=x=0:y=0,hwdownload,format=nv12,format=rgb24")
    else:
        graph += "[bg];[bg][0:v]overlay=x=0:y=0,format=rgb24"
    args = base + ["-filter_complex", graph, "-frames:v", "3", "-threads", "1",
                   "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
    stats, errors = {}, []
    output = io.BytesIO()
    with tempfile.TemporaryFile(dir=r"D:\LeafRayData\temp\v12") as raw:
        for alpha in (0, 128, 255):
            raw.write(bytes((0, 0, 255, alpha)) * 128 * 64)
        raw.flush()
        try:
            await run_codec_multi("ffmpeg", args, [raw], output, use_stdin_for_single=True,
                                  limit=128*64*9, timeout=20, stats=stats, on_stderr_line=errors.append)
        except WorkerError as exc:
            return dict(passed=False, error=exc.failure.name, stats=stats,
                        diagnostic=[line.decode(errors="replace")[:150] for line in errors[:3]])
    data = output.getvalue()
    pixels = [list(data[i:i+3]) for i in range(0, len(data), 128*64*3)]
    target = [(0,0,255), (128,0,127), (255,0,0)]
    passed = len(data) == 128*64*9 and all(
        abs(value - expected) <= 10 for i, rgb in enumerate(target)
        for c, expected in enumerate(rgb)
        for value in data[i*24576+c:(i+1)*24576:3])
    return dict(passed=passed, stats=stats, rgb=pixels)


async def main():
    for route in (False, True):
        result = await composite(route)
        print(json.dumps(dict(qsv=route, **result)))
        if not result["passed"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
