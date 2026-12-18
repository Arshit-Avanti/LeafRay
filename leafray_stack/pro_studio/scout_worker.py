"""Isolated CV + MediaPipe + Whisper source scouting subprocess for PY_ENV_PYTHON."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unicodedata
import wave
from typing import Any, Optional

from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg, resolve_ffprobe

from .beat_grid import analyze_audio_beats
from .body_vfx import select_peak_action_window
from .camera_rig import OneEuroFilter2D, extract_salient_pivot, summarize_optical_flow
from .tracker_norfair import NorfairPivotTracker
from .grader import measure_neutral_lab
from .lip_sync import extract_viseme_cues
from .moment_selection import measure_frame
from .narrative_editor import detect_clean_dialogue_windows

MODELS_DIR = Path(r"D:\LeafRayData\models")
SCOUT_CACHE_DIR = Path(r"D:\LeafRayData\temp\pro_studio_cache\scout")
SCOUT_SCHEMA_VERSION = "v3_fast_pose_speech"


def _resolve_scout_cache_dir(cache_dir: Optional[Path] = None) -> Path:
    if cache_dir is not None:
        return Path(cache_dir)
    env_dir = os.environ.get("LEAFRAY_SCOUT_CACHE_DIR", "").strip()
    return Path(env_dir) if env_dir else SCOUT_CACHE_DIR


def _file_sha256(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


@dataclass
class SourceAnalysis:
    alias: str
    path: str
    kind: str
    duration_s: float
    width: int
    height: int
    fps: float
    has_audio: bool
    mean_luma: float = 0.45
    warmth_rb: float = 0.0
    motion_score: float = 0.0
    human_fraction: float = 0.0
    face_center: Optional[tuple[float, float]] = None
    pose_peak_s: float = 0.0
    cleanest_zone: str = "top_right"
    contact_sheet_path: str = ""
    vision_summary: str = ""
    vision_lighting: str = ""
    vision_subjects: list[str] = field(default_factory=list)
    vision_clear_zones: list[str] = field(default_factory=list)
    transcript_words: list[dict[str, Any]] = field(default_factory=list)
    transcript_text: str = ""
    clean_dialogue_windows: list[dict[str, Any]] = field(default_factory=list)
    cinematography: dict[str, Any] = field(default_factory=dict)
    beat_grid: dict[str, Any] = field(default_factory=dict)
    lip_sync_cues: list[dict[str, Any]] = field(default_factory=list)
    moment_samples: list[dict[str, Any]] = field(default_factory=list)
    audio_levels: list[float] = field(default_factory=list)
    pivot_track: list[dict[str, Any]] = field(default_factory=list)
    pivot_source: str = "salient"
    optical_flow_summary: dict[str, Any] = field(default_factory=dict)
    highlight_energy: dict[str, Any] = field(default_factory=dict)
    pose_velocity_curve: list[dict[str, Any]] = field(default_factory=list)
    pose_peak_window: dict[str, Any] = field(default_factory=dict)
    lab_stats: dict[str, float] = field(default_factory=dict)


def _probe_media(path: Path) -> dict[str, Any]:
    raw = subprocess.check_output(
        [resolve_ffprobe(), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
        timeout=25, **SAFE_SUBPROCESS_KWARGS,
    ).decode("utf-8", errors="replace")
    info = json.loads(raw)
    dur = float(info["format"]["duration"])
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    fps = 24.0
    if v and v.get("r_frame_rate") and "/" in str(v["r_frame_rate"]):
        num, den = str(v["r_frame_rate"]).split("/", 1)
        fps = float(num) / max(1.0, float(den))
        if fps > 120.0 or fps < 5.0:
            fps = 30.0
    return {
        "kind": "video" if v else "audio",
        "duration_s": round(dur, 3),
        "width": int(v["width"]) if v else 0,
        "height": int(v["height"]) if v else 0,
        "fps": round(fps, 3),
        "has_audio": a is not None,
    }


def _extract_pcm16_16k(path: Path, max_s: float = 115.0) -> bytes:
    proc = subprocess.run(
        [
            resolve_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-t", f"{max_s:.2f}", "-i", str(path),
            "-vn", "-ar", "16000", "-ac", "1", "-f", "wav", "pipe:1",
        ],
        capture_output=True, timeout=45, **SAFE_SUBPROCESS_KWARGS,
    )
    if proc.returncode != 0 or len(proc.stdout) < 16000:
        return b""
    try:
        with wave.open(io.BytesIO(proc.stdout)) as w:
            frames = w.readframes(w.getnframes())
    except Exception:
        return b""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as dst:
        dst.setparams((1, 2, 16000, 0, "NONE", ""))
        dst.writeframes(frames)
    return buf.getvalue()


def _audio_has_speech(pcm_wav: bytes) -> bool:
    if not pcm_wav:
        return False
    from .audio_vad import detect_speech_segments_vad

    res = detect_speech_segments_vad(pcm_wav, unload_after=False)
    return bool(res.get("has_speech"))


def _filter_hallucinated_words(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip non-speech Whisper hallucinations (e.g., repeated single modifier symbols)."""
    cleaned: list[dict[str, Any]] = []
    for w in words:
        txt = str(w.get("text") or "").strip()
        if not txt:
            continue
        has_alnum = any(unicodedata.category(ch)[0] in ("L", "N") for ch in txt)
        if not has_alnum:
            continue
        if len(txt) <= 2 and any(0x0250 <= ord(ch) <= 0x02AF or 0x1D00 <= ord(ch) <= 0x1DBF for ch in txt):
            continue
        if not txt.isascii() and len(txt) >= 10 and (len(set(txt)) / len(txt)) < 0.30:
            continue
        cleaned.append(w)
    if not cleaned:
        return []
    tokens = [str(w.get("text") or "").strip().lower() for w in cleaned]
    unique = set(tokens)
    if len(tokens) >= 6 and len(unique) <= 2:
        # Repeated single symbol/gibberish loop across whole clip (e.g. non-speech music)
        if all(len(t) <= 2 or not t.isascii() for t in unique):
            return []
    top_freq = max(tokens.count(u) for u in unique)
    if len(tokens) >= 8 and top_freq / len(tokens) >= 0.72 and any(not u.isascii() for u in unique):
        return []
    return cleaned


def scout_sources(
    source_paths: list[Path],
    work_dir: Path,
    *,
    cache_dir: Optional[Path] = None,
    stats_out: Optional[dict[str, Any]] = None,
) -> tuple[list[dict[str, Any]], str]:
    import cv2
    import numpy as np
    from leafray_stack.autonomous.local_inference import transcribe, wait_for_inference_slot
    from .vfx_effects import FaceTracker, PoseTracker

    cdir = _resolve_scout_cache_dir(cache_dir)
    cdir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    analyses: list[SourceAnalysis] = []
    v_idx = 0
    a_idx = 0
    pose_model = MODELS_DIR / "pose_landmarker_lite.task"
    face_model = MODELS_DIR / "blaze_face_short_range.tflite"
    pose_tr = None
    face_tr = None

    stats: dict[str, int] = {
        "cache_hits": 0,
        "cache_misses": 0,
        "whisper_ran": 0,
        "whisper_skipped": 0,
        "pose_frames_processed": 0,
        "pose_frames_skipped": 0,
    }

    def _get_pose_tr():
        nonlocal pose_tr
        if pose_tr is None and pose_model.is_file():
            pose_tr = PoseTracker(str(pose_model))
        return pose_tr

    def _get_face_tr():
        nonlocal face_tr
        if face_tr is None and face_model.is_file():
            face_tr = FaceTracker(str(face_model))
        return face_tr

    try:
        for src in source_paths:
            src_sha = _file_sha256(src)
            cache_json = cdir / f"{src_sha}_{SCOUT_SCHEMA_VERSION}.json"
            cache_jpg = cdir / f"{src_sha}_{SCOUT_SCHEMA_VERSION}.jpg"

            if cache_json.is_file():
                try:
                    cached = json.loads(cache_json.read_text(encoding="utf-8"))
                    kind = cached.get("kind", "video")
                    if kind == "audio":
                        alias = f"a{a_idx}"
                        a_idx += 1
                        cached["alias"] = alias
                        cached["path"] = str(src)
                        if cached.get("face_center") is not None:
                            cached["face_center"] = tuple(cached["face_center"])
                        analyses.append(SourceAnalysis(**cached))
                        stats["cache_hits"] += 1
                        continue
                    elif cache_jpg.is_file():
                        alias = f"c{v_idx}"
                        v_idx += 1
                        sheet_out = work_dir / f"scout_{alias}.jpg"
                        shutil.copy2(cache_jpg, sheet_out)
                        cached["alias"] = alias
                        cached["path"] = str(src)
                        cached["contact_sheet_path"] = str(sheet_out)
                        if cached.get("face_center") is not None:
                            cached["face_center"] = tuple(cached["face_center"])
                        analyses.append(SourceAnalysis(**cached))
                        stats["cache_hits"] += 1
                        continue
                except Exception:
                    pass

            stats["cache_misses"] += 1
            meta = _probe_media(src)
            if meta["kind"] == "audio":
                alias = f"a{a_idx}"
                a_idx += 1
                bg = analyze_audio_beats(src)
                item = SourceAnalysis(
                    alias=alias, path=str(src), kind="audio",
                    duration_s=meta["duration_s"], width=0, height=0, fps=0.0, has_audio=True,
                    beat_grid=bg,
                )
                analyses.append(item)
                tmp_c = cache_json.with_suffix(".tmp")
                tmp_c.write_text(json.dumps(asdict(item)), encoding="utf-8")
                tmp_c.replace(cache_json)
                continue

            alias = f"c{v_idx}"
            v_idx += 1
            dur = meta["duration_s"]
            cap = cv2.VideoCapture(str(src))
            sample_ts = [min(max(0.05, dur - 0.1), (i + 0.4) / 6.0 * dur) for i in range(6)]
            tiles: list[np.ndarray] = []
            lumas: list[float] = []
            warms: list[float] = []
            motions: list[float] = []
            prev_g = None
            zone_edges: dict[str, list[float]] = {"top_left": [], "top_right": [], "bottom_left": [], "bottom_right": []}
            human_hits = 0
            best_vel = -1.0
            pose_peak_s = dur * 0.5
            face_xy = None

            p_tr = _get_pose_tr()
            f_tr = _get_face_tr()
            if p_tr is not None:
                p_tr.reset_temporal()
            for ts in sample_ts:
                cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                lumas.append(float(gray.mean() / 255.0))
                b_m, _, r_m = cv2.mean(small)[:3]
                warms.append(float((r_m - b_m) / 255.0))
                if prev_g is not None:
                    motions.append(float(np.mean(np.abs(gray.astype(np.float32) - prev_g.astype(np.float32)))))
                prev_g = gray

                gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
                gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
                mag = np.sqrt(gx * gx + gy * gy)
                hh, ww = mag.shape
                zone_edges["top_left"].append(float(mag[0:int(hh * 0.35), 0:int(ww * 0.45)].mean()))
                zone_edges["top_right"].append(float(mag[0:int(hh * 0.35), int(ww * 0.55):ww].mean()))
                zone_edges["bottom_left"].append(float(mag[int(hh * 0.65):hh, 0:int(ww * 0.45)].mean()))
                zone_edges["bottom_right"].append(float(mag[int(hh * 0.65):hh, int(ww * 0.55):ww].mean()))

                if p_tr is not None:
                    p_res = p_tr.track(small, fps=6.0 / max(dur, 0.01))
                    stats["pose_frames_processed"] += 1
                    if p_res.get("detected"):
                        human_hits += 1
                        vel = float(p_res.get("peak_velocity_px_s", 0.0))
                        if vel > best_vel:
                            best_vel = vel
                            pose_peak_s = ts
                if f_tr is not None:
                    f_res = f_tr.get_face_center_norm(small)
                    if f_res != (0.5, 0.38):
                        face_xy = f_res

                tile = cv2.resize(frame, (480, 270), interpolation=cv2.INTER_AREA)
                cv2.rectangle(tile, (0, 0), (132, 24), (10, 12, 16), -1)
                cv2.putText(tile, f"{alias} {ts:.1f}s", (8, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (240, 220, 165), 1, cv2.LINE_AA)
                tiles.append(tile)
            # Linear sequential decode for local flow & adaptive pose measurements
            samples = []
            prior = None
            frame_step = max(0.25, dur / 96)
            pose_stride = 2 if dur <= 18.0 else 3
            run_dense_pose = (p_tr is not None) and (human_hits > 0)
            run_dense_face = (f_tr is not None) and (face_xy is not None or human_hits > 0)
            pivot_filter = OneEuroFilter2D(min_cutoff=1.0, beta=0.02, d_cutoff=1.0)
            norfair_pivot = NorfairPivotTracker()
            pivot_track: list[dict[str, Any]] = []
            pivot_counts: dict[str, int] = {}
            pose_vel_curve: list[dict[str, Any]] = []
            lab_samples: list[dict[str, float]] = []
            if p_tr is not None:
                p_tr.reset_temporal()
                best_vel = 0.0

            src_fps = max(5.0, float(meta["fps"] or 24.0))
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            cur_fidx = -1
            max_grab_gap = max(12, int(round(src_fps * 1.5)))
            sh_small = max(32, min(568, round(320 * meta["height"] / max(1, meta["width"]))))

            for ts in np.arange(0.0, dur, frame_step):
                target_fidx = max(0, int(round(float(ts) * src_fps)))
                if cur_fidx >= 0 and 0 < (target_fidx - cur_fidx) <= max_grab_gap:
                    for _ in range(target_fidx - cur_fidx - 1):
                        if not cap.grab():
                            break
                    ok, frame = cap.read()
                elif target_fidx == cur_fidx:
                    continue
                else:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, target_fidx)
                    ok, frame = cap.read()
                cur_fidx = target_fidx
                if not ok or frame is None:
                    continue
                small = cv2.resize(frame, (320, sh_small), interpolation=cv2.INTER_AREA)
                if len(samples) % 4 == 0:
                    lab_samples.append(measure_neutral_lab(small))
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                dt = float(ts - samples[-1]["t"]) if samples else frame_step
                sample = measure_frame(gray, prior, float(ts), dt)
                raw_px, raw_py, p_src = None, None, "salient"
                if (run_dense_pose or sample["cut"]) and p_tr is not None and (len(samples) % pose_stride == 0 or sample["cut"]):
                    if sample["cut"]:
                        p_tr.reset_temporal()
                        pivot_filter.reset()
                    pose = p_tr.track(small, fps=1.0 / (pose_stride * frame_step))
                    stats["pose_frames_processed"] += 1
                    sample["pose"] = float(pose.get("peak_velocity_px_s", 0.0))
                    if sample["pose"] > best_vel:
                        pose_peak_s, best_vel = float(ts), sample["pose"]
                    if pose.get("detected"):
                        joints = pose.get("joints") or {}
                        j_norm = pose.get("joints_norm") or {}
                        act_j = str(pose.get("active_joint") or "right_wrist")
                        act_xy = j_norm.get(act_j) or (0.5, 0.45, 0.0)
                        pose_vel_curve.append({
                            "t": round(float(ts), 3),
                            "v": round(float(pose.get("norm_velocity", 0.0)), 4),
                            "accel": round(float(pose.get("norm_accel", 0.0)), 4),
                            "active_joint": act_j,
                            "joint_xy": [round(float(act_xy[0]), 4), round(float(act_xy[1]), 4)],
                        })
                        rw = joints.get("right_wrist")
                        lw = joints.get("left_wrist")
                        if sample["pose"] > 45.0 and (rw or lw):
                            best_w = rw if (rw and (not lw or rw[2] >= lw[2])) else lw
                            if best_w and best_w[2] > 0.40:
                                raw_px, raw_py = best_w[0] / 320.0, best_w[1] / sh_small
                                p_src = "wrist"
                        if raw_px is None and pose.get("center"):
                            cx, cy = pose["center"]
                            raw_px, raw_py = float(cx) / 320.0, float(cy) / sh_small
                            p_src = "torso"
                else:
                    stats["pose_frames_skipped"] += 1

                if raw_px is None and run_dense_face and f_tr is not None and len(samples) % 3 == 0:
                    f_res = f_tr.get_face_center_norm(small)
                    if f_res != (0.5, 0.38):
                        raw_px, raw_py, p_src = f_res[0], f_res[1], "face"
                if raw_px is None and face_xy is not None:
                    raw_px, raw_py, p_src = face_xy[0], face_xy[1], "face"
                if raw_px is None:
                    raw_px, raw_py = extract_salient_pivot(small)
                    p_src = "salient"
                nf_xy = norfair_pivot.update([(raw_px, raw_py)])
                if nf_xy is not None:
                    raw_px, raw_py = nf_xy
                sx, sy = pivot_filter.filter(raw_px, raw_py, float(ts))
                pivot_track.append({
                    "t": round(float(ts), 3),
                    "x": round(max(0.05, min(0.95, sx)), 4),
                    "y": round(max(0.05, min(0.95, sy)), 4),
                    "source": p_src,
                })
                pivot_counts[p_src] = pivot_counts.get(p_src, 0) + 1
                samples.append(sample)
                prior = gray
            cap.release()

            while len(tiles) < 6:
                tiles.append(np.zeros((270, 480, 3), dtype=np.uint8))
            grid = np.vstack([np.hstack(tiles[0:3]), np.hstack(tiles[3:6])])
            sheet_out = work_dir / f"scout_{alias}.jpg"
            sheet_out.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(sheet_out), grid, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            tmp_jpg = cache_jpg.with_suffix(".tmp.jpg")
            shutil.copy2(sheet_out, tmp_jpg)
            tmp_jpg.replace(cache_jpg)
            cleanest = min(zone_edges, key=lambda k: sum(zone_edges[k]) / max(1, len(zone_edges[k])))

            words: list[dict[str, Any]] = []
            tx_text = ""
            clean_wins: list[dict[str, Any]] = []
            bg_v: dict[str, Any] = {}
            visemes: list[dict[str, Any]] = []
            levels = []
            if meta["has_audio"]:
                bg_v = analyze_audio_beats(src)
                pcm = _extract_pcm16_16k(src)
                if pcm:
                    with wave.open(io.BytesIO(pcm)) as wav_file:
                        while chunk := wav_file.readframes(4000):
                            arr = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768
                            levels.append(round(float(np.sqrt(np.mean(arr ** 2))), 5))
                if _audio_has_speech(pcm):
                    stats["whisper_ran"] += 1
                    try:
                        asr_backend = os.environ.get("LEAFRAY_ASR_BACKEND", "auto")
                        asr_lang = os.environ.get("LEAFRAY_ASR_LANG", "auto")
                        with wait_for_inference_slot(30):
                            if asr_backend not in ("", "auto", "whisper_cpp"):
                                from .speech_asr import transcribe_with_backend

                                wres = transcribe_with_backend(pcm, backend=asr_backend, language=asr_lang)
                            else:
                                wres = transcribe(pcm, language=asr_lang)
                        words = _filter_hallucinated_words(list(wres.get("words") or []))
                        tx_text = " ".join(str(w.get("text") or "").strip() for w in words).strip()
                        if words:
                            visemes = extract_viseme_cues(transcript_words=words, duration_s=dur).get("mouthCues", [])[:120]
                        if len(words) >= 6:
                            raw_wins = detect_clean_dialogue_windows(words, dur)
                            merged: list[dict[str, Any]] = []
                            for w_item in raw_wins:
                                if not merged:
                                    merged.append(dict(w_item))
                                else:
                                    prev = merged[-1]
                                    gap = w_item["source_in_s"] - prev["source_out_s"]
                                    cur_span = w_item["source_out_s"] - prev["source_in_s"]
                                    if gap <= 0.45 and cur_span <= 12.5 and len(raw_wins) > 5:
                                        prev["source_out_s"] = w_item["source_out_s"]
                                        prev["text"] = (prev["text"] + " " + w_item["text"]).strip()
                                    else:
                                        merged.append(dict(w_item))
                            clean_wins = merged
                    except Exception:
                        words = []
                else:
                    stats["whisper_skipped"] += 1
            else:
                stats["whisper_skipped"] += 1

            mean_l = round(float(np.mean(lumas)) if lumas else 0.45, 3)
            mean_m = round(float(np.mean(motions)) if motions else 0.0, 2)
            flow_summary = summarize_optical_flow(samples, dur, mean_motion=mean_m)
            head_flares = [float(s.get("flare", 0.0)) for s in samples[:max(1, len(samples) // 5)]]
            tail_flares = [float(s.get("flare", 0.0)) for s in samples[-max(1, len(samples) // 5):]]
            hi_energy = {
                "head_flare": round(max(head_flares, default=0.0), 4),
                "tail_flare": round(max(tail_flares, default=0.0), 4),
                "peak_flare": round(max((float(s.get("flare", 0.0)) for s in samples), default=0.0), 4),
            }
            dominant_pivot_src = (
                "face" if face_xy is not None and pivot_counts.get("face", 0) >= 1
                else (max(pivot_counts, key=lambda k: pivot_counts[k]) if pivot_counts else "salient")
            )
            pose_peak_win = select_peak_action_window(pose_vel_curve, dur) if pose_vel_curve else {}
            if pose_peak_win and pose_peak_win.get("peak_t_s") is not None:
                pose_peak_s = float(pose_peak_win["peak_t_s"])
            clip_lab = {
                "l_med": round(float(np.median([s["l_med"] for s in lab_samples])) if lab_samples else mean_l * 100.0, 3),
                "a_med": round(float(np.median([s["a_med"] for s in lab_samples])) if lab_samples else 0.0, 3),
                "b_med": round(float(np.median([s["b_med"] for s in lab_samples])) if lab_samples else 0.0, 3),
                "sharp_med": round(float(np.median([s["sharp"] for s in samples])) if samples else 0.0, 2),
                "clipped_mean": round(float(np.mean([s["clipped"] for s in samples])) if samples else 0.0, 4),
            }
            # rea-video structured cinematography breakdown + optional TransNetV2 neural cut detection
            neural_cuts = None
            if dur >= 6.0:
                try:
                    from .shot_boundaries import detect_shot_boundaries_neural

                    sb = detect_shot_boundaries_neural(src)
                    neural_cuts = sb.get("boundaries_s")
                except Exception:
                    neural_cuts = None
            cinema_meta = {
                "shot_size": "medium_close_up" if face_xy else ("full_shot" if human_hits > 0 else "close_up"),
                "camera_move": "handheld" if mean_m > 8.0 else ("track" if mean_m > 3.5 else "static"),
                "lighting_mood": "high_contrast_chiaroscuro" if mean_l < 0.34 else ("soft_key" if mean_l < 0.65 else "bright_high_key"),
                "top_left_busy": (sum(zone_edges["top_left"]) / max(1, len(zone_edges["top_left"]))) > 22.0,
                **({"neural_cut_boundaries_s": neural_cuts} if neural_cuts else {}),
            }

            item = SourceAnalysis(
                alias=alias,
                path=str(src),
                kind="video",
                duration_s=dur,
                width=meta["width"],
                height=meta["height"],
                fps=meta["fps"],
                has_audio=meta["has_audio"],
                mean_luma=mean_l,
                warmth_rb=round(float(np.mean(warms)) if warms else 0.0, 3),
                motion_score=mean_m,
                human_fraction=round(human_hits / max(1, len(sample_ts)), 2),
                face_center=face_xy,
                pose_peak_s=round(pose_peak_s, 2),
                cleanest_zone=cleanest,
                contact_sheet_path=str(sheet_out),
                transcript_words=words,
                transcript_text=tx_text,
                clean_dialogue_windows=clean_wins,
                cinematography=cinema_meta,
                beat_grid=bg_v,
                lip_sync_cues=visemes,
                moment_samples=samples,
                audio_levels=levels if meta["has_audio"] else [0.0] * min(460, int(dur * 4 + 1)),
                pivot_track=pivot_track,
                pivot_source=dominant_pivot_src,
                optical_flow_summary=flow_summary,
                highlight_energy=hi_energy,
                pose_velocity_curve=pose_vel_curve,
                pose_peak_window=pose_peak_win,
                lab_stats=clip_lab,
            )
            analyses.append(item)
            tmp_c = cache_json.with_suffix(".tmp")
            tmp_c.write_text(json.dumps(asdict(item)), encoding="utf-8")
            tmp_c.replace(cache_json)
    finally:
        if pose_tr:
            pose_tr.close()
        if face_tr:
            face_tr.close()
        try:
            from .audio_vad import unload_vad_model

            unload_vad_model()
        except Exception:
            pass

    if stats_out is not None:
        stats_out.update(stats)

    # Build ONE compact composite master contact sheet (<= 960px wide)
    video_clips = [a for a in analyses if a.kind == "video"]
    rows_imgs: list[np.ndarray] = []
    for c in video_clips[:4]:
        img = cv2.imread(c.contact_sheet_path)
        if img is not None:
            if len(video_clips) == 1:
                rows_imgs.append(cv2.resize(img, (768, 288), interpolation=cv2.INTER_AREA))
            else:
                t_start = img[0:270, 0:480]
                t_mid = img[0:270, 960:1440]
                t_end = img[270:540, 960:1440]
                row = np.hstack([t_start, t_mid, t_end])
                rows_imgs.append(cv2.resize(row, (768, 144), interpolation=cv2.INTER_AREA))
    master_sheet_path = ""
    if rows_imgs:
        ms_p = work_dir / "master_scout_sheet.jpg"
        cv2.imwrite(str(ms_p), np.vstack(rows_imgs), [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        master_sheet_path = str(ms_p)

    return [asdict(a) for a in analyses], master_sheet_path


if __name__ == "__main__":
    cfg = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if cfg.get("asr_backend"):
        os.environ["LEAFRAY_ASR_BACKEND"] = str(cfg["asr_backend"])
    if cfg.get("asr_lang"):
        os.environ["LEAFRAY_ASR_LANG"] = str(cfg["asr_lang"])
    scout_stats: dict[str, Any] = {}
    rows, master = scout_sources(
        [Path(p) for p in cfg["source_paths"]],
        Path(cfg["work_dir"]),
        cache_dir=Path(cfg["cache_dir"]) if cfg.get("cache_dir") else None,
        stats_out=scout_stats,
    )
    Path(cfg["out_json"]).write_text(
        json.dumps({"analyses": rows, "master_sheet_path": master, "scout_stats": scout_stats}),
        encoding="utf-8",
    )
