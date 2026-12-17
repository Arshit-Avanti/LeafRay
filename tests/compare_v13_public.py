"""Create a local-only, side-by-side proof from a completed approved Studio run."""
import argparse
import asyncio
from contextlib import ExitStack
import io
import json
from pathlib import Path
import re

from leafray_worker.decoder import run_codec_multi
from leafray_worker.local_files import DATA_ROOT, locked_reader, locked_directory, fingerprint
from leafray_worker.subject_light import PUBLIC_SHA


async def compare(folder):
    if not re.fullmatch(r"v13-human-[a-z0-9_]{8}", folder):
        raise ValueError("Expected a public test folder name")
    root = DATA_ROOT/"temp"/folder
    with ExitStack() as stack:
        stack.enter_context(locked_directory(root))
        report = stack.enter_context(locked_reader(root/"receipt.json"))
        result = json.loads(report.read(2**20))["result"]
        if not re.fullmatch("job-[0-9a-f]{16}", result["job_id"]):
            raise ValueError("Invalid job")
        video = root/"data/projects/public-v13/outputs"/(result["job_id"]+".mp4")
        raw = DATA_ROOT/"production_evolution/benchmark_002/raw/moving_human_001.webm"
        sources = [stack.enter_context(locked_reader(path)) for path in (raw, video)]
        if [fingerprint(s) for s in sources] != [PUBLIC_SHA, result["sha256"]]:
            raise ValueError("Source or export mismatch")
        effect = result["creative_evaluation"].get("subject_effect", {})
        start = int(effect.get("start_frame", 180))
        frames = [30, 60, start, start+15, start+29]
        if not 75 <= start <= 446:
            raise ValueError("Invalid range")
        select = "+".join(f"eq(n\\,{i})" for i in sorted(set(frames)))
        graph = ";".join(f"[{i}:v]fps=30:start_time=0,tpad=stop_mode=clone:stop=20,select='{select}',"
                         f"scale=512:288,setsar=1,setpts=N/(30*TB)[v{i}]" for i in (0,1))
        graph += ";[v0][v1]hstack=inputs=2:shortest=1,tile=1x5[out]"
        args = ["-v","error","-threads","2","-protocol_whitelist","fd","-f","matroska","-fd","3","-i","fd:",
                "-threads","2","-protocol_whitelist","fd","-f","mov","-enable_drefs","0","-use_absolute_path","0",
                "-fd","4","-i","fd:","-filter_complex_threads","2","-filter_complex",graph,
                "-map","[out]","-frames:v","1","-q:v","3","-c:v","mjpeg","-f","image2pipe","pipe:1"]
        output = io.BytesIO()
        await run_codec_multi("ffmpeg", args, sources, output, limit=4<<20, timeout=55)
        if not output.getvalue().endswith(b"\xff\xd9"):
            raise ValueError("Incomplete comparison")
        with (root/"comparison.jpg").open("xb") as dest:
            dest.write(output.getbuffer())
        print(result["sha256"], frames, output.tell())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    asyncio.run(compare(parser.parse_args().folder))
