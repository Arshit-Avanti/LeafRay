"""Local-only replay of the consented synthetic transcript fixture."""
import argparse
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import mkdtemp

from leafray_worker.worker import LeafRayWorker
from leafray_worker.application_controller import ApplicationController, ApplicationEditRequest
from leafray_worker.decoder import BIN
from leafray_stack.autonomous.transcript_edit import find_retakes, transcript_program
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS


async def replay(approved):
    base = Path(r"D:\LeafRayData\temp\v10")
    audio = base/"synthetic.wav"
    if sha256(audio.read_bytes()).hexdigest() != "854248479a724e5f4045bc6e3e4d2d109a2a22fb54c4d2c6f780eaacce197742":
        raise ValueError("Unexpected audio fixture")
    words = json.loads((base/"words.json").read_text(encoding="utf8"))
    words += [dict(w, start=w["start"]+10, end=w["end"]+10) for w in words]
    proposals = find_retakes(words, base)
    if not approved:
        print(json.dumps(proposals, ensure_ascii=False, indent=2))
        return
    root = Path(mkdtemp(dir=base, prefix="transcript-"))
    video = root/"takes.mp4"
    subprocess.run([str(BIN/"ffmpeg.exe"), "-v", "error", "-f", "lavfi", "-i",
                    "testsrc2=size=320x180:rate=30:duration=20", "-i", str(audio),
                    "-filter_complex", "[1:a]apad=whole_dur=10,atrim=duration=10,asplit[x][y];"
                    "[x][y]concat=n=2:v=0:a=1[a]", "-map", "0:v", "-map", "[a]",
                    "-c:v", "libx264", "-c:a", "aac", str(video)],
                   check=True, timeout=45, **SAFE_SUBPROCESS_KWARGS)
    worker = LeafRayWorker(data_root=root/"data")
    pid = "synthetic-retake"
    worker.repo.create_project(project_id=pid, name="Synthetic Retake", workspace_root=worker.data_root/"projects"/pid)
    aid = (await worker.media.import_file(pid, video))["asset_id"]
    program = transcript_program(aid, 600, proposals, approved, 320, 180)
    ctrl = ApplicationController()
    report = ctrl.submit(worker, pid, "synthetic-takes", ApplicationEditRequest(engine="native", program=program))
    preview, final = await ctrl.run_jobs(worker, report["jobs"], timeout_s=100)
    proof = dict(approved=approved, program=program.model_dump(mode="json"), preview=preview, final=final)
    (root/"proof.json").write_text(json.dumps(proof, indent=2))
    if preview["status"] != "succeeded" or final["status"] != "succeeded":
        raise RuntimeError(root)
    print(root, final["result"]["total_duration_ms"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve", action="append")
    asyncio.run(replay(parser.parse_args().approve))
