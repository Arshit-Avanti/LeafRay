"""Professional NLE timeline export (FCP7 XML + CMX 3600 EDL) and WyattBlue/auto-editor integration."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any
from urllib.parse import quote
import xml.etree.ElementTree as ET

from leafray_stack.engines.python import PY_ENV_ROOT, SAFE_SUBPROCESS_KWARGS


def resolve_auto_editor() -> str | None:
    """Return path to prebuilt WyattBlue/auto-editor CLI executable if installed."""
    for candidate in (
        PY_ENV_ROOT / "Scripts" / "auto-editor.exe",
        PY_ENV_ROOT / "bin" / "auto-editor",
    ):
        if candidate.is_file():
            return str(candidate)
    return shutil.which("auto-editor")


def _tc(seconds: float, fps: float) -> str:
    rate = max(1, int(round(fps)))
    total_frames = max(0, int(round(float(seconds) * fps)))
    ff = total_frames % rate
    secs = total_frames // rate
    ss = secs % 60
    mm = (secs // 60) % 60
    hh = secs // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def export_pro_nle_timeline(
    composition: dict[str, Any],
    out_path: str | Path,
    *,
    fmt: str = "xml",
) -> Path:
    """Export frame-accurate FCP7 XML (Premiere/Resolve) or CMX 3600 EDL for the edited timeline."""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    meta = composition.get("meta") or {}
    shots = (composition.get("timeline") or {}).get("shots") or []
    fps = float(meta.get("fps") or 24.0)
    timebase = max(1, int(round(fps)))
    title = str(meta.get("title") or meta.get("id") or "LeafRay_Timeline")
    width = int(meta.get("width") or 1920)
    height = int(meta.get("height") or 1080)

    fmt_l = str(fmt or dest.suffix.lstrip(".")).strip().lower()
    if fmt_l == "edl" or dest.suffix.lower() == ".edl":
        lines = [f"TITLE: {title}", "FCM: NON-DROP FRAME", ""]
        for idx, sh in enumerate(shots, start=1):
            src_name = Path(str(sh.get("source_path") or f"CLIP_{idx}")).name
            s_in = float(sh.get("source_in_s", 0.0))
            s_out = float(sh.get("source_out_s", s_in + 1.0))
            r_in = float(sh.get("timeline_start_s", 0.0))
            r_out = float(sh.get("timeline_end_s", r_in + (s_out - s_in)))
            tr = "C" if str(sh.get("transition_in") or "cut") == "cut" else "D 012"
            lines.append(
                f"{idx:03d}  {src_name[:8]:<8} V     {tr:<8} "
                f"{_tc(s_in, fps)} {_tc(s_out, fps)} {_tc(r_in, fps)} {_tc(r_out, fps)}"
            )
            lines.append(f"* FROM CLIP NAME: {src_name}")
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return dest

    # FCP7 XMEML (supported by DaVinci Resolve, Adobe Premiere Pro, and Final Cut Pro tools)
    root = ET.Element("xmeml", version="4")
    seq = ET.SubElement(root, "sequence", id="leafray-seq")
    ET.SubElement(seq, "name").text = title
    dur_frames = max(1, int(round(float(meta.get("duration_s") or 1.0) * fps)))
    ET.SubElement(seq, "duration").text = str(dur_frames)
    rate_el = ET.SubElement(seq, "rate")
    ET.SubElement(rate_el, "timebase").text = str(timebase)
    ET.SubElement(rate_el, "ntsc").text = "FALSE"
    media = ET.SubElement(seq, "media")
    video = ET.SubElement(media, "video")
    fmt_el = ET.SubElement(video, "format")
    sc = ET.SubElement(fmt_el, "samplecharacteristics")
    ET.SubElement(sc, "width").text = str(width)
    ET.SubElement(sc, "height").text = str(height)
    track = ET.SubElement(video, "track")

    for idx, sh in enumerate(shots, start=1):
        clip = ET.SubElement(track, "clipitem", id=f"clipitem-{idx}")
        src_p = str(sh.get("source_path") or "")
        ET.SubElement(clip, "name").text = Path(src_p).name or f"clip_{idx}"
        ET.SubElement(clip, "start").text = str(int(round(float(sh.get("timeline_start_s", 0.0)) * fps)))
        ET.SubElement(clip, "end").text = str(int(round(float(sh.get("timeline_end_s", 1.0)) * fps)))
        ET.SubElement(clip, "in").text = str(int(round(float(sh.get("source_in_s", 0.0)) * fps)))
        ET.SubElement(clip, "out").text = str(int(round(float(sh.get("source_out_s", 1.0)) * fps)))
        file_el = ET.SubElement(clip, "file", id=f"file-{idx}")
        ET.SubElement(file_el, "name").text = Path(src_p).name
        uri_path = quote(src_p.replace("\\", "/"), safe=":/")
        ET.SubElement(file_el, "pathurl").text = f"file://localhost/{uri_path.lstrip('/')}"

    ET.indent(root, space="  ")
    dest.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    return dest


def run_auto_editor_export(
    media_path: str | Path,
    out_xml_or_mp4: str | Path,
    *,
    export_format: str = "resolve",
) -> Path:
    """Invoke WyattBlue/auto-editor directly for silence/motionless pruning or NLE project export."""
    exe = resolve_auto_editor()
    if not exe:
        raise FileNotFoundError("auto-editor CLI executable is not installed in PY_ENV_ROOT")
    src = Path(media_path)
    dst = Path(out_xml_or_mp4)
    dst.parent.mkdir(parents=True, exist_ok=True)
    args = [str(src), "-o", str(dst)]
    if export_format in ("resolve", "premiere", "final-cut-pro"):
        args = [str(src), "--export", export_format, "-o", str(dst)]
    proc = subprocess.run(
        [exe, *args],
        capture_output=True, text=True, timeout=180, **SAFE_SUBPROCESS_KWARGS,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"auto-editor failed: {proc.stderr or proc.stdout}")
    return dst
