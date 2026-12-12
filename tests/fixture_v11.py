"""Synthetic local SAPI race and graphic reference. No network."""
import asyncio
import json
from pathlib import Path
import subprocess
import wave
from tempfile import mkdtemp

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor, QFont, QPolygonF, QLinearGradient, QPen

from leafray_worker.worker import LeafRayWorker
from leafray_worker.application_controller import ApplicationController, ApplicationEditRequest
from leafray_worker.decoder import BIN
from leafray_stack.autonomous.speech_edit import semantic_cut
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS

BASE = Path(r"D:\LeafRayData\temp\v11")


def speech(root):
    chunks, words, sections = [], [], []
    cursor = 0
    for i in range(15):
        with wave.open(str(BASE/f"line{i}.wav")) as line:
            rate = line.getframerate()
            audio = line.readframes(line.getnframes())
        length = len(audio)/2/rate
        data = (BASE/f"line{i}.txt").read_text(encoding="utf-8-sig").splitlines()
        starts, tokens = zip(*(item.split("|") for item in data))
        # Calibrate engine clock drift against actual PCM duration.
        scale = min(1, (length-.28)*1000/int(starts[-1]))
        times = [cursor + int(t)*scale/1000 for t in starts]+[cursor + length-.10]
        for j, text in enumerate(tokens):
            suffix = ("?" if i in (0,10) else ".") if j == len(tokens)-1 and i != 2 else ""
            words.append(dict(text=text+suffix, start=times[j], end=times[j+1]-.01))
        sections.append(cursor)
        gap = {2:.82, 6:2.5, 8:1.85}.get(i, .28)
        chunks.extend([audio, bytes(2*round(rate*gap))])
        cursor += length + round(rate*gap)/rate
    with wave.open(str(root/"speech.wav"), "wb") as out:
        out.setparams((1,2,rate,0,"NONE",""))
        out.writeframes(b"".join(chunks))
    return words, sections, int(cursor*30)


def paint(i, t, fraction):
    image = QImage(960, 540, QImage.Format.Format_RGB888)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    sky = QLinearGradient(0,0,960,540)
    sky.setColorAt(0,QColor(("#101539","#20414f","#542c46","#133545")[i%4]))
    sky.setColorAt(1,QColor(("#49427c","#08736e","#a54641","#32658c")[i%4]))
    p.fillRect(image.rect(), sky)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffbb66"))
    p.drawEllipse(680,95,156,156)
    for n in range(14):
        x = int((n*99-65*t)%1340)-190
        p.setBrush(QColor(12,22,45,120))
        p.drawRect(x, 420-(n*37)%130, 105, 260)
        p.setBrush(QColor(255,255,255,90))
        p.drawRoundedRect(x,115+(37*n)%220,80,3,1,1)
    p.setPen(QColor("#97fff1"))
    p.setFont(QFont("Segoe UI",12,700))
    p.drawText(52,55,"AERO   /   FIELD TEST                                      PAPER   ×   POWER")
    p.setFont(QFont("Segoe UI",29,800))
    p.setPen(QColor("#ffffff"))
    p.drawText(48,115,("Air race" if i<2 else "Wing lab" if i<6 else "Head start" if i<9 else
                         "Battery flat" if i<11 else "Finish line" if i<12 else "Results" if i<14 else "Next flight"))
    p.save()
    p.translate(130+fraction*430, 296-46*fraction)
    p.rotate(-7)
    p.setPen(Qt.PenStyle.NoPen)
    for color, pts in [("#f4f6ff",[(0,0),(260,-20),(70,48)]),("#b2bfff",[(70,48),(260,-20),(60,83)]),
                       ("#65ece3",[(60,83),(110,48),(260,-20),(126,95)])]:
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF([QPointF(*xy) for xy in pts]))
    p.restore()
    p.save()
    p.translate(540+fraction*140 if i<9 else 246, 207 if i<9 else 433)
    p.setPen(QPen(QColor("#181c35"),9))
    p.drawLine(-60,0,60,0)
    p.setBrush(QColor("#ffd573"))
    p.drawRoundedRect(-35,-14,70,34,10,10)
    p.setPen(QPen(QColor("#eef5ff"),5))
    for x in (-63,63):
        p.drawLine(x,-22,x,0)
        p.drawLine(x-28,-22,x+28,-22)
    p.restore()
    p.fillRect(50,490,860,4,QColor("#303958"))
    p.fillRect(50,490,int(860*fraction),4,QColor("#77ffdd"))
    p.end()
    return bytes(image.constBits())


def movie(root, name, starts, frames, fps):
    path = root/(name+".mp4")
    with subprocess.Popen([str(BIN/"ffmpeg.exe"), "-v","error","-f","rawvideo","-pix_fmt","rgb24",
                           "-s","960x540","-r",str(fps),"-i","pipe:0","-i",str(root/"speech.wav"),
                           "-c:v","libx264","-threads","2","-preset","veryfast","-pix_fmt","yuv420p",
                           "-c:a","aac","-ar","48000","-shortest",str(path)], **dict(SAFE_SUBPROCESS_KWARGS, stdin=subprocess.PIPE)) as proc:
        for frame in range(frames):
            t = frame/fps
            i = sum(start<=t for start in starts)-1
            end = starts[i+1] if i+1<len(starts) else frames/fps
            proc.stdin.write(paint(i,t,(t-starts[i])/(end-starts[i])))
        proc.stdin.close()
        if proc.wait(timeout=40):
            raise RuntimeError("fixture failed")
    return path


async def create():
    root = Path(mkdtemp(dir=BASE, prefix="race-"))
    print(root,flush=True)
    words, sections, frames = speech(root)
    video = movie(root,"raw",sections,frames,30)
    movie(root,"reference",[0,2,5,9,10.5,13],15*30,30)
    worker = LeafRayWorker(data_root=root/"data")
    pid = "synthetic-race"
    worker.repo.create_project(project_id=pid, name="Air race", workspace_root=worker.data_root/"projects"/pid)
    aid = (await worker.media.import_file(pid, video))["asset_id"]
    # Leave a frame of tail padding for AAC packet rounding.
    program, decisions, mapped = semantic_cut(aid, frames-1, words, width=960, height=540)
    print(decisions,flush=True)
    ctrl = ApplicationController()
    report = ctrl.submit(worker,pid,"speech-cut",ApplicationEditRequest(engine="native",program=program))
    preview, final = await ctrl.run_jobs(worker,report["jobs"],timeout_s=240)
    proof = dict(words=words, mapped=mapped, decisions=decisions, program=program.model_dump(mode="json"),
                 preview=preview, final=final)
    (root/"proof.json").write_text(json.dumps(proof,indent=2))
    print(preview["status"], final["status"], final["error_message"],flush=True)


if __name__ == "__main__":
    import os
    os.environ["QT_QPA_PLATFORM"] = "windows"
    app = QGuiApplication([])
    from PySide6.QtGui import QFontDatabase
    if "Segoe UI" not in QFontDatabase.families():
        raise RuntimeError("Fixture typography unavailable")
    asyncio.run(create())
