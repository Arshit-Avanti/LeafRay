"""Deep Multimodal Footage Intelligence: Temporal CV + Audio Onset/Spectral + Spatial Saliency + AI Understanding.

Computes PySceneDetect scene boundaries, Farneback optical flow magnitude & direction,
multi-window temporal shot candidates (opening, peak-action, closing), 3x3 edge-saliency
safe overlay zones, Lucas-Kanade focal anchor tracking, librosa audio RMS/onset/spectral
character, labeled chronological filmstrip grids, and multimodal AI comprehension via
Gemini 3.8 Flash (`thinkingLevel="medium"`) with Antigravity fallback.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS, studio_python

from .ai_provider import AIProviderHub


@dataclass
class ShotCandidate:
    start_ms: int
    end_ms: int
    duration_ms: int
    motion_score: float
    sharpness_score: float
    exposure_luma: float
    quality_score: float
    is_usable: bool = True
    notes: str = ""


@dataclass
class AudioTelemetry:
    rms_dbfs: float = -70.0
    peak_dbfs: float = -70.0
    integrated_lufs: float = -70.0
    spectral_centroid_hz: float = 0.0
    onset_times_ms: list[int] = field(default_factory=list)
    audio_character: str = "silent"
    measured_ms: int = 0
    levels: list[dict] = field(default_factory=list)


@dataclass
class ClipIntelligence:
    asset_id: str
    path: str
    asset_kind: str  # "video" | "image" | "audio"
    duration_ms: int
    width: int
    height: int
    fps: float
    has_audio: bool
    sharpness: float
    exposure_luma: float
    contrast_std: float
    motion_magnitude: float
    camera_shake_index: float
    camera_motion_class: str = "static"  # "static" | "smooth_glide" | "pan" | "handheld"
    flow_direction: str = "steady"
    peak_action_ms: int = 0
    cleanest_overlay_zone: str = "bottom_left"
    color_warmth_rb_diff: float = 0.0
    tracked_anchor_norm: list[tuple[float, float]] = field(default_factory=list)
    dominant_hex: list[str] = field(default_factory=list)
    cuts_ms: list[int] = field(default_factory=list)
    recommended_in_ms: int = 0
    recommended_out_ms: int = 0
    best_windows: list[ShotCandidate] = field(default_factory=list)
    sample_frame_paths: list[str] = field(default_factory=list)
    filmstrip_grid_path: str = ""
    audio_telemetry: AudioTelemetry = field(default_factory=AudioTelemetry)
    semantic_summary: str = ""
    temporal_progression: str = ""
    detected_subjects: list[str] = field(default_factory=list)
    lighting_mood: str = ""
    shot_scale: str = ""
    narrative_beats: list[str] = field(default_factory=list)
    usable_quality_score: float = 0.5
    samples: list[dict] = field(default_factory=list)
    human_presence_fraction: float = 0.0
    subject_trajectory: list[dict[str, float]] = field(default_factory=list)
    free_safe_zones: list[str] = field(default_factory=lambda: ["bottom_left", "bottom_right", "top_left", "top_right"])
    transcript_words: list[dict[str, Any]] = field(default_factory=list)
    transcript_language: str = ""
    transcript_summary: str = ""


@dataclass
class FootageIntelligenceReport:
    clips: list[ClipIntelligence]
    dominant_aspect_ratio: str
    total_raw_video_ms: int
    has_embedded_dialogue_or_audio: bool
    has_external_audio_assets: bool
    vision_provider: str
    vision_model: str
    detected_subject_domain: str = ""
    semantic_overview: str = ""
    story_potential: str = ""
    audio_environment: str = ""
    recommended_global_safe_zone: str = "bottom_left"
    audio_waveform_sheet_path: str = ""
    master_sheet_path: str = ""
    story_order_hint: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def evidence(self):
        return [{
            "asset_id": c.asset_id,
            "observed": {"sampled_frames": c.samples, "duration_ms": c.duration_ms, "scene_changes_ms": c.cuts_ms[:64],
                         "audio_ms": c.audio_telemetry.measured_ms, "levels": c.audio_telemetry.levels,
                         "onsets_ms": c.audio_telemetry.onset_times_ms},
            "inferred": {"camera": c.camera_motion_class, "audio": c.audio_telemetry.audio_character,
                         "visual_summary": c.semantic_summary, "progression": c.temporal_progression,
                         "subjects": c.detected_subjects, "lighting": c.lighting_mood, "scale": c.shot_scale},
            "uncertain": ["speech untranscribed", "events between samples"] +
                         ([] if c.semantic_summary else ["no semantic coverage"]),
        } for c in self.clips]

    def to_compact_dict(self) -> dict[str, Any]:
        return {
            "dominant_aspect_ratio": self.dominant_aspect_ratio,
            "total_raw_video_ms": self.total_raw_video_ms,
            "has_embedded_dialogue_or_audio": self.has_embedded_dialogue_or_audio,
            "has_external_audio_assets": self.has_external_audio_assets,
            "vision_provider": self.vision_provider,
            "vision_model": self.vision_model,
            "detected_subject_domain": self.detected_subject_domain,
            "semantic_overview": self.semantic_overview,
            "story_potential": self.story_potential,
            "audio_environment": self.audio_environment,
            "recommended_global_safe_zone": self.recommended_global_safe_zone,
            "story_order_hint": self.story_order_hint,
            "clips": [
                {
                    "asset_id": c.asset_id,
                    "asset_kind": c.asset_kind,
                    "duration_ms": c.duration_ms,
                    "resolution": f"{c.width}x{c.height}",
                    "has_audio": c.has_audio,
                    "sharpness": round(c.sharpness, 1),
                    "exposure_luma": round(c.exposure_luma, 3),
                    "motion_magnitude": round(c.motion_magnitude, 3),
                    "camera_shake_index": round(c.camera_shake_index, 3),
                    "camera_motion_class": c.camera_motion_class,
                    "flow_direction": c.flow_direction,
                    "peak_action_ms": c.peak_action_ms,
                    "cleanest_overlay_zone": c.cleanest_overlay_zone,
                    "color_warmth_rb_diff": round(c.color_warmth_rb_diff, 3),
                    "dominant_hex": c.dominant_hex,
                    "cuts_ms": c.cuts_ms[:64],
                    "recommended_in_ms": c.recommended_in_ms,
                    "recommended_out_ms": c.recommended_out_ms,
                    "best_windows": [
                        {
                            "start_ms": w.start_ms,
                            "end_ms": w.end_ms,
                            "quality": w.quality_score,
                            "notes": w.notes,
                        }
                        for w in c.best_windows
                    ],
                    "weak_samples_ms": [x["ms"] for x in c.samples if x["quality"] < 0.18][:8],
                    "audio_coverage_ms": c.audio_telemetry.measured_ms,
                    "audio_character": c.audio_telemetry.audio_character,
                    "audio_rms_dbfs": c.audio_telemetry.rms_dbfs,
                    "audio_onsets_ms": c.audio_telemetry.onset_times_ms[:12],
                    "usable_quality_score": round(c.usable_quality_score, 3),
                    "semantic_summary": c.semantic_summary,
                    "temporal_progression": c.temporal_progression,
                    "detected_subjects": c.detected_subjects,
                    "lighting_mood": c.lighting_mood,
                    "shot_scale": c.shot_scale,
                    "narrative_beats": c.narrative_beats,
                    "human_presence_fraction": round(c.human_presence_fraction, 3),
                    "subject_trajectory": c.subject_trajectory[:8],
                    "free_safe_zones": c.free_safe_zones[:4],
                    "transcript_language": c.transcript_language,
                    "transcript_summary": c.transcript_summary[:240],
                    "transcript_word_count": len(c.transcript_words),
                }
                for c in self.clips
            ],
        }


_CV_AND_AUDIO_SCRIPT = r'''
import json, pathlib, shutil, subprocess, sys
import av, cv2, librosa, numpy as np, pyloudnorm as pyln, soundfile as sf
from scenedetect import SceneManager, open_video
from scenedetect.detectors import ContentDetector

spec = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
sys.path.insert(0, spec["repo_root"])
from leafray_stack.engines.python import SAFE_SUBPROCESS_KWARGS, resolve_ffmpeg

ffmpeg = resolve_ffmpeg()
out_dir = pathlib.Path(spec["frames_dir"])
out_dir.mkdir(parents=True, exist_ok=True)
results = []
waveform_panels = []
master_rows = []
audio_preview_wav = None

def extract_palette(bgr_img, k=4):
    small = cv2.resize(bgr_img, (96, 54), interpolation=cv2.INTER_AREA).reshape(-1, 3).astype(np.float32)
    _, labels, centers = cv2.kmeans(
        small, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0), 2, cv2.KMEANS_PP_CENTERS
    )
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    return [f"#{int(max(0,min(255,round(centers[i][2])))):02X}{int(max(0,min(255,round(centers[i][1])))):02X}{int(max(0,min(255,round(centers[i][0])))):02X}" for i in order]

def cleanest_corner_zone(gray_img):
    gx = cv2.Sobel(gray_img, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray_img, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx * gx + gy * gy)
    h, w = mag.shape
    zones = {
        "bottom_left": float(mag[int(h*0.62):h, 0:int(w*0.48)].mean()),
        "bottom_right": float(mag[int(h*0.62):h, int(w*0.52):w].mean()),
        "top_left": float(mag[0:int(h*0.35), 0:int(w*0.48)].mean()),
        "top_right": float(mag[0:int(h*0.35), int(w*0.52):w].mean()),
    }
    return min(zones, key=zones.get)

def analyze_audio_stream(src_path, aid, is_external):
    global audio_preview_wav
    tmp_wav = out_dir / f"{aid}_tmp_a.wav"
    tel = {"rms_dbfs": -70.0, "peak_dbfs": -70.0, "integrated_lufs": -70.0, "spectral_centroid_hz": 0.0, "onset_times_ms": [], "audio_character": "silent"}
    try:
        rc = subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-t", "120.0", "-i", str(src_path), "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(tmp_wav)],
            capture_output=True, **SAFE_SUBPROCESS_KWARGS
        ).returncode
        if rc != 0 or not tmp_wav.is_file():
            return tel
        y, sr = sf.read(str(tmp_wav), dtype="float32", always_2d=False)
        if len(y) < sr // 4:
            tmp_wav.unlink(missing_ok=True)
            return tel
        rms = float(np.sqrt(np.mean(y ** 2))) + 1e-12
        peak = float(np.max(np.abs(y))) + 1e-12
        rms_db = float(20.0 * np.log10(rms))
        peak_db = float(20.0 * np.log10(peak))
        try:
            meter = pyln.Meter(sr)
            lufs = float(meter.integrated_loudness(np.column_stack([y, y])))
        except Exception:
            lufs = rms_db
        centroid = float(np.mean(librosa.feature.spectral_centroid(y=y, sr=sr)))
        onsets = librosa.onset.onset_detect(y=y, sr=sr)
        onset_ms = [int(round(t * 1000.0)) for t in librosa.frames_to_time(onsets, sr=sr)[:24]]
        if rms_db < -52.0:
            char = "near_silent"
        elif len(onset_ms) >= 6 and centroid > 1800:
            char = "rhythmic_percussive"
        elif 700 <= centroid <= 2600 and len(onset_ms) >= 2:
            char = "speech_or_foreground_foley"
        else:
            char = "warm_room_ambience"
        tel = {
            "rms_dbfs": round(rms_db, 2),
            "peak_dbfs": round(peak_db, 2),
            "integrated_lufs": round(lufs, 2),
            "spectral_centroid_hz": round(centroid, 1),
            "onset_times_ms": onset_ms,
            "audio_character": char,
            "measured_ms": round(len(y)*1000/sr),
            "levels": [{"ms": round(i*1000/sr),
                        "rms_dbfs": round(float(20*np.log10(max(1e-6, np.sqrt(np.mean(y[i:i+2*sr]**2))))), 1)}
                       for i in range(0, len(y), 2*sr)],
        }
        # Draw compact waveform panel
        pw, ph = 640, 120
        panel = np.full((ph, pw, 3), (18, 22, 28), dtype=np.uint8)
        step = max(1, len(y) // pw)
        for x in range(pw):
            seg = y[x*step:(x+1)*step]
            if len(seg) > 0:
                a_max = min(1.0, float(np.max(np.abs(seg))) * 2.5)
                h_bar = max(1, int(a_max * (ph // 2 - 14)))
                cv2.line(panel, (x, ph//2 - h_bar), (x, ph//2 + h_bar), (110, 195, 240), 1)
        for om in onset_ms:
            ox = int((om * sr / (1000 * len(y))) * pw)
            if 0 <= ox < pw:
                cv2.line(panel, (ox, 16), (ox, ph-16), (95, 200, 145), 1)
        cv2.putText(panel, f"{aid[:16]} ({char}) RMS={rms_db:.1f}dB C={int(centroid)}Hz", (10, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (230, 235, 242), 1, cv2.LINE_AA)
        waveform_panels.append(panel)
        if is_external and audio_preview_wav is None and rms_db > -55.0:
            # Save bounded 6s WAV preview <= 250KB for multimodal listening
            prev_wav = out_dir / "audio_preview_snippet.wav"
            subprocess.run(
                [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-t", "5.5", "-i", str(tmp_wav), "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(prev_wav)],
                capture_output=True, **SAFE_SUBPROCESS_KWARGS
            )
            if prev_wav.is_file() and prev_wav.stat().st_size <= 2_500_000:
                audio_preview_wav = str(prev_wav)
    except Exception:
        pass
    finally:
        if spec.get("keep_speech_wav") and tmp_wav.is_file():
            try:
                dst_wav = out_dir / f"{aid}_speech_16k.wav"
                if tmp_wav.stat().st_size <= 4_000_000:
                    shutil.copy2(tmp_wav, dst_wav)
                    tel["speech_wav_path"] = str(dst_wav)
            except Exception:
                pass
        if spec.get("local_dialogue") and tmp_wav.is_file():
            tmp_wav.rename(out_dir / "dialogue.wav")
        else:
            tmp_wav.unlink(missing_ok=True)
    return tel

from concurrent.futures import ThreadPoolExecutor
audio_pool = ThreadPoolExecutor(max_workers=1)
audio_jobs = {a["asset_id"]: audio_pool.submit(analyze_audio_stream, pathlib.Path(a["path"]),
              a["asset_id"], a["asset_kind"] == "audio") for a in spec["assets"]
              if a["asset_kind"] == "audio" or a["has_audio"]}
for item in spec["assets"]:
    aid = item["asset_id"]
    p = pathlib.Path(item["path"])
    kind = item["asset_kind"]
    info = {
        "asset_id": aid, "path": str(p), "asset_kind": kind,
        "duration_ms": int(round(float(item.get("duration_seconds", 0.0)) * 1000)),
        "width": 0, "height": 0, "fps": 0.0, "has_audio": bool(item.get("has_audio", False)),
        "sharpness": 0.0, "exposure_luma": 0.5, "contrast_std": 0.0,
        "motion_magnitude": 0.0, "camera_shake_index": 0.0, "camera_motion_class": "static",
        "flow_direction": "steady", "peak_action_ms": 0,
        "cleanest_overlay_zone": "bottom_left", "color_warmth_rb_diff": 0.0,
        "tracked_anchor_norm": [], "dominant_hex": [], "cuts_ms": [],
        "recommended_in_ms": 0, "recommended_out_ms": 0,
        "sample_frame_paths": [], "filmstrip_grid_path": "", "usable_quality_score": 0.6, "best_windows": [],
        "audio_telemetry": {"rms_dbfs": -70.0, "peak_dbfs": -70.0, "integrated_lufs": -70.0, "spectral_centroid_hz": 0.0, "onset_times_ms": [], "audio_character": "silent"},
    }
    if not p.is_file():
        results.append(info)
        continue

    if kind == "audio":
        results.append(info)
        continue

    if kind == "image":
        img = cv2.imread(str(p))
        if img is not None:
            h, w = img.shape[:2]
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            info["width"], info["height"], info["fps"] = int(w), int(h), 30.0
            info["duration_ms"] = max(info["duration_ms"], 3500)
            info["recommended_out_ms"] = 3500
            info["sharpness"] = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            info["exposure_luma"] = float(gray.mean() / 255.0)
            info["contrast_std"] = float(gray.std() / 255.0)
            info["color_warmth_rb_diff"] = float((img[...,2].mean() - img[...,0].mean()) / 255.0)
            info["cleanest_overlay_zone"] = cleanest_corner_zone(gray)
            info["dominant_hex"] = extract_palette(img)
            thumb = out_dir / f"{aid}_f0.jpg"
            cv2.imwrite(str(thumb), cv2.resize(img, (min(w, 640), max(2, int(round(h * min(w, 640) / w)))), interpolation=cv2.INTER_AREA), [int(cv2.IMWRITE_JPEG_QUALITY), 84])
            info["sample_frame_paths"] = [str(thumb)]
            info["filmstrip_grid_path"] = str(thumb)
            frame = cv2.resize(img, (640, 360), interpolation=cv2.INTER_AREA)
            cv2.putText(frame, aid, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255,255,255), 2)
            master_rows.append(frame)
        results.append(info)
        continue

    container = av.open(str(p))
    vstream = next((s for s in container.streams if s.type == "video"), None)
    if vstream is None:
        container.close()
        results.append(info)
        continue
    fps = float(vstream.average_rate) if vstream.average_rate else 24.0
    dur_ms = int(round(float(container.duration / av.time_base) * 1000)) if container.duration else info["duration_ms"]
    info["width"], info["height"], info["fps"], info["duration_ms"] = int(vstream.width), int(vstream.height), round(fps, 3), max(dur_ms, 500)
    container.close()

    cuts_ms = []
    try:
        video = open_video(str(p))
        sm = SceneManager()
        sm.add_detector(ContentDetector(threshold=26.0, min_scene_len=12))
        sm.detect_scenes(video, frame_skip=2)
        for s_start, _ in sm.get_scene_list():
            ms = int(round(s_start.get_seconds() * 1000))
            if ms > 250:
                cuts_ms.append(ms)
    except Exception:
        pass
    info["cuts_ms"] = cuts_ms

    cap = cv2.VideoCapture(str(p))
    total_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or max(1, int(fps * (info["duration_ms"] / 1000.0)))))
    sample_count = min(24, max(8, info["duration_ms"] // 420))
    indices = sorted({int(round(i * (total_frames - 1) / max(1, sample_count - 1))) for i in range(sample_count)})
    # Both sides of representative scene changes, bounded independently of duration.
    cuts = [cuts_ms[i] for i in np.linspace(0, len(cuts_ms)-1, min(10, len(cuts_ms)), dtype=int)]
    indices = sorted(set(indices) | {min(total_frames-1, max(0, round((cut+offset)*fps/1000)))
                                     for cut in cuts for offset in (-100, 100)})
    frame_scores = []
    prev_small = None
    prev_vec = None
    mid_frame = None
    lk_pts = None
    tracked_norm = []
    type_zones = {}
    zone_votes = {}
    warmth_vals = []
    flow_vec_sum = [0.0, 0.0]

    # Pick chronological positions across the video for filmstrip grid (6 panels for single video, 4 for multi).
    want_tiles = 6 if len([a for a in spec["assets"] if a["asset_kind"] in ("video", "image")]) == 1 else 4
    if len(indices) >= want_tiles:
        strip_picks = sorted({indices[int(round(k * (len(indices) - 1) / max(1, want_tiles - 1)))] for k in range(want_tiles)})
    else:
        strip_picks = list(indices)
    if cuts and want_tiles == 4:
        center = cuts[len(cuts)//2]
        strip_picks = sorted({indices[0], indices[-1], *[min(indices, key=lambda i: abs(i*1000/fps-center-offset))
                                                         for offset in (-100, 100)]})
    strip_tiles = []
    matte_want = min(10, max(4, len(indices)))
    matte_picks = set(indices[i] for i in np.linspace(0, len(indices) - 1, min(matte_want, len(indices)), dtype=int)) if indices else set()
    matte_frames_rgb = []
    matte_ts_ms = []

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, bgr = cap.read()
        if not ok or bgr is None:
            continue
        pts_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
        ts_ms = round(pts_ms if np.isfinite(pts_ms) and pts_ms > 0 else idx * 1000 / max(1.0, fps))
        sw = 320
        sh = max(2, int(round(bgr.shape[0] * sw / bgr.shape[1])))
        small = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        luma = float(gray.mean() / 255.0)
        cstd = float(gray.std() / 255.0)
        warmth_vals.append(float((small[...,2].mean() - small[...,0].mean()) / 255.0))
        # Candidate text rows: clusters of small aligned glyph-like contours.
        glyphs = {}
        for contour in cv2.findContours(cv2.Canny(gray, 65, 145), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            x,y,w,h = cv2.boundingRect(contour)
            if 2 <= w <= 19 and 3 <= h <= 18:
                key = (round((y+h)/5), "left" if x < sw/2 else "right")
                glyphs[key] = glyphs.get(key, 0)+1
        if glyphs and max(glyphs.values()) >= 4:
            row, side = max(glyphs, key=glyphs.get)
            type_zones[ts_ms] = ("top_" if row*5 < sh/2 else "bottom_")+side
        z = cleanest_corner_zone(gray)
        zone_votes[z] = zone_votes.get(z, 0) + 1

        flow_mag = 0.0
        shake = 0.0
        if prev_small is not None:
            flow = cv2.calcOpticalFlowFarneback(prev_small, gray, None, 0.5, 2, 11, 2, 5, 1.1, 0)
            mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
            flow_mag = float(np.percentile(mag, 75))
            mean_vec = (float(flow[..., 0].mean()), float(flow[..., 1].mean()))
            flow_vec_sum[0] += mean_vec[0]
            flow_vec_sum[1] += mean_vec[1]
            if prev_vec is not None:
                dot = mean_vec[0] * prev_vec[0] + mean_vec[1] * prev_vec[1]
                norm = (np.hypot(*mean_vec) * np.hypot(*prev_vec)) + 1e-6
                if dot / norm < -0.25 and flow_mag > 1.2:
                    shake = min(1.0, flow_mag / 5.0)
            prev_vec = mean_vec
            if lk_pts is not None and len(lk_pts) > 0:
                nxt, st, _ = cv2.calcOpticalFlowPyrLK(prev_small, gray, lk_pts, None)
                good = nxt[st == 1] if nxt is not None and st is not None else np.empty((0, 2))
                if len(good) > 0:
                    cx, cy = float(good[:, 0].mean() / sw), float(good[:, 1].mean() / sh)
                    tracked_norm.append([round(cx, 3), round(cy, 3)])
                    lk_pts = good.reshape(-1, 1, 2)
        else:
            lk_pts = cv2.goodFeaturesToTrack(gray, maxCorners=6, qualityLevel=0.05, minDistance=20)
            if lk_pts is not None and len(lk_pts) > 0:
                cx, cy = float(lk_pts[:, 0, 0].mean() / sw), float(lk_pts[:, 0, 1].mean() / sh)
                tracked_norm.append([round(cx, 3), round(cy, 3)])
        prev_small = gray

        exp_pen = abs(luma - 0.46) * 1.4
        black_pen = 1.5 if luma < 0.06 or luma > 0.94 else 0.0
        q_score = max(0.05, min(1.0, (min(sharp / 450.0, 1.0) * 0.40 + min(cstd / 0.25, 1.0) * 0.28 + min(flow_mag / 3.0, 0.35) * 0.32 - exp_pen * 0.35 - shake * 0.35 - black_pen)))
        frame_scores.append((ts_ms, sharp, luma, cstd, flow_mag, shake, q_score))

        if idx in strip_picks:
            if len(strip_tiles) == len(strip_picks) // 2:
                mid_frame = bgr
            tw = 320
            th = max(2, int(round(bgr.shape[0] * tw / bgr.shape[1])))
            tile = cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA)
            if len(info["sample_frame_paths"]) < 3:
                thumb = out_dir / f"{aid}_f{len(info['sample_frame_paths'])}.jpg"
                cv2.imwrite(str(thumb), tile, [int(cv2.IMWRITE_JPEG_QUALITY), 84])
                info["sample_frame_paths"].append(str(thumb))
            # Annotate timestamp header on tile for chronological AI temporal inspection
            labeled = tile.copy()
            cv2.rectangle(labeled, (0, 0), (tw, 22), (10, 12, 16), -1)
            cv2.putText(labeled, f"{aid[-8:]} @ {ts_ms/1000.0:.2f}s  m={flow_mag:.1f} q={q_score:.2f}", (6, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (240, 240, 245), 1, cv2.LINE_AA)
            strip_tiles.append(labeled)
        if idx in matte_picks and len(matte_frames_rgb) < 10:
            probe_rgb = cv2.cvtColor(cv2.resize(bgr, (256, 144), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
            matte_frames_rgb.append(probe_rgb.tobytes())
            matte_ts_ms.append(int(ts_ms))
    cap.release()
    if matte_frames_rgb:
        mpath = out_dir / f"{aid}_matte_probe.rgb"
        mpath.write_bytes(b"".join(matte_frames_rgb))
        info["matte_probe_path"] = str(mpath)
        info["matte_probe_ts_ms"] = matte_ts_ms

    info["samples"] = [{"ms": int(t), "possible_type_zone": type_zones.get(t), "motion": round(float(m),2), "luma": round(float(l),3),
                        "quality": round(float(q),2)} for t, _, l, _, m, _, q in frame_scores]
    if strip_tiles:
        grid_path = out_dir / f"{aid}_filmstrip.jpg"
        if len(strip_tiles) >= 6:
            r0 = np.hstack(strip_tiles[:3])
            r1 = np.hstack(strip_tiles[3:6])
            grid = np.vstack([r0, r1])
            cv2.imwrite(str(grid_path), grid, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            info["filmstrip_grid_path"] = str(grid_path)
            band_h = 26
            band = np.full((band_h, grid.shape[1], 3), (18, 22, 28), dtype=np.uint8)
            cv2.putText(
                band,
                f"CLIP {len(master_rows)+1} id={aid} | dur={info['duration_ms']}ms | 6 chronological keyframes",
                (10, 18),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (145, 225, 255),
                1,
                cv2.LINE_AA,
            )
            master_rows.append(np.vstack([band, grid]))
        else:
            while len(strip_tiles) < 4:
                strip_tiles.append(strip_tiles[-1].copy())
            top_row = np.hstack(strip_tiles[:2])
            bot_row = np.hstack(strip_tiles[2:4])
            grid = np.vstack([top_row, bot_row])
            cv2.imwrite(str(grid_path), grid, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
            info["filmstrip_grid_path"] = str(grid_path)
            strip_1x4 = np.hstack(strip_tiles[:4])
            band_h = 26
            band = np.full((band_h, strip_1x4.shape[1], 3), (18, 22, 28), dtype=np.uint8)
            cv2.putText(
                band,
                f"CLIP {len(master_rows)+1} id={aid} | dur={info['duration_ms']}ms | chronological samples",
                (10, 18),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (145, 225, 255),
                1,
                cv2.LINE_AA,
            )
            master_rows.append(np.vstack([band, strip_1x4]))

    if mid_frame is not None:
        info["dominant_hex"] = extract_palette(mid_frame)
    if zone_votes:
        info["cleanest_overlay_zone"] = max(zone_votes, key=zone_votes.get)
    info["tracked_anchor_norm"] = tracked_norm[:12]

    if frame_scores:
        info["sharpness"] = float(np.mean([x[1] for x in frame_scores]))
        info["exposure_luma"] = float(np.mean([x[2] for x in frame_scores]))
        info["contrast_std"] = float(np.mean([x[3] for x in frame_scores]))
        info["motion_magnitude"] = float(np.mean([x[4] for x in frame_scores]))
        info["camera_shake_index"] = float(np.mean([x[5] for x in frame_scores]))
        info["color_warmth_rb_diff"] = float(np.mean(warmth_vals)) if warmth_vals else 0.0
        info["usable_quality_score"] = float(np.percentile([x[6] for x in frame_scores], 70))
        peak_row = max(frame_scores, key=lambda x: x[4] * 0.6 + x[6] * 0.4)
        info["peak_action_ms"] = int(peak_row[0])

        fx, fy = flow_vec_sum[0], flow_vec_sum[1]
        if abs(fx) > abs(fy) * 1.3 and abs(fx) > 2.5:
            info["flow_direction"] = "rightward_pan" if fx > 0 else "leftward_pan"
        elif abs(fy) > abs(fx) * 1.3 and abs(fy) > 2.5:
            info["flow_direction"] = "downward_tilt" if fy > 0 else "upward_tilt"

        if info["camera_shake_index"] > 0.28:
            info["camera_motion_class"] = "handheld"
        elif info["motion_magnitude"] > 1.4:
            info["camera_motion_class"] = "pan"
        elif info["motion_magnitude"] > 0.45:
            info["camera_motion_class"] = "smooth_glide"
        else:
            info["camera_motion_class"] = "static"

        # Compute up to 3 distinct temporal windows (early, peak_action, resolve) for multi-cut editing
        dur = info["duration_ms"]
        seg_len = min(4000, max(1800, dur // 3))
        candidates = []
        thirds = [(0, dur // 3, "early_establish"), (dur // 3, (2 * dur) // 3, "peak_action_mid"), ((2 * dur) // 3, dur, "late_resolve")]
        bounds = [0] + cuts_ms + [dur]
        scenes = [(a,b,"scene") for a,b in zip(bounds, bounds[1:]) if b-a>=1500]
        for t_lo, t_hi, label in (scenes if cuts_ms and scenes else thirds):
            sub = [x for x in frame_scores if t_lo <= x[0] <= t_hi]
            if not sub:
                continue
            peak_pt = max(sub, key=lambda x: x[6])
            w_start = max(0, min(dur - seg_len, int(peak_pt[0]) - seg_len // 2))
            if label == "scene":
                w_start = max(t_lo, min(w_start, t_hi - seg_len))
            w_end = min(t_hi if label == "scene" else dur, w_start + seg_len)
            if w_end - w_start >= 1500:
                candidates.append({
                    "start_ms": int(w_start),
                    "end_ms": int(w_end),
                    "duration_ms": int(w_end - w_start),
                    "motion_score": round(float(np.mean([x[4] for x in sub])), 3),
                    "sharpness_score": round(float(np.mean([x[1] for x in sub])), 1),
                    "exposure_luma": round(float(np.mean([x[2] for x in sub])), 3),
                    "quality_score": round(float(np.mean([x[6] for x in sub])), 3),
                    "is_usable": float(np.mean([x[6] for x in sub])) >= 0.24,
                    "notes": label,
                })
        if not candidates:
            candidates.append({
                "start_ms": 0, "end_ms": min(dur, 4200), "duration_ms": min(dur, 4200),
                "motion_score": round(info["motion_magnitude"], 3), "sharpness_score": round(info["sharpness"], 1),
                "exposure_luma": round(info["exposure_luma"], 3), "quality_score": round(info["usable_quality_score"], 3),
                "is_usable": True, "notes": "full_clip_window",
            })
        best = max(candidates, key=lambda c: c["quality_score"])
        info["recommended_in_ms"], info["recommended_out_ms"] = best["start_ms"], best["end_ms"]
        info["best_windows"] = sorted(candidates, key=lambda w: -w["quality_score"])[:6]
    else:
        info["recommended_in_ms"] = 0
        info["recommended_out_ms"] = min(info["duration_ms"], 4200)

    results.append(info)

audio_pool.shutdown(wait=True)
for clip in results:
    if clip["asset_id"] in audio_jobs:
        clip["audio_telemetry"] = audio_jobs[clip["asset_id"]].result()
wave_sheet_path = ""
if waveform_panels:
    wgrid = np.vstack(waveform_panels[:4])
    wp = out_dir / "audio_waveform_sheet.png"
    cv2.imwrite(str(wp), wgrid)
    wave_sheet_path = str(wp)

master_sheet_path = ""
if master_rows:
    target_w = 1000
    norm_rows = []
    for row in master_rows[:12]:
        if row.shape[1] != target_w:
            nh = max(2, int(round(row.shape[0] * target_w / row.shape[1])))
            row = cv2.resize(row, (target_w, nh), interpolation=cv2.INTER_AREA)
        norm_rows.append(row)
    ms_path = out_dir / "master_clips_contact_sheet.jpg"
    for i in range(0, len(norm_rows), 6):
        dest = ms_path if i == 0 else out_dir / "second_sheet.jpg"
        cv2.imwrite(str(dest), np.vstack(norm_rows[i:i+6]), [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    master_sheet_path = str(ms_path)

print(json.dumps({"clips": results, "waveform_sheet_path": wave_sheet_path, "master_sheet_path": master_sheet_path, "audio_preview_wav": audio_preview_wav}))
'''


def _vision_schema(num_clips: int = 8, valid_ids: list[str] | None = None) -> dict[str, Any]:
    mc = max(1, min(12, int(num_clips)))
    id_prop: dict[str, Any] = {"type": "string"}
    if valid_ids:
        id_prop["enum"] = list(valid_ids)
    return {
        "type": "object",
        "properties": {
            "detected_subject_domain": {"type": "string", "maxLength": 48},
            "semantic_overview": {"type": "string", "maxLength": 160},
            "story_potential": {"type": "string", "maxLength": 140},
            "audio_environment": {"type": "string", "maxLength": 80},
            "story_order_hint": {"type": "array", "maxItems": mc, "items": dict(id_prop)},
            "clips": {
                "type": "array",
                "maxItems": mc,
                "items": {
                    "type": "object",
                    "properties": {
                        "asset_id": dict(id_prop),
                        "semantic_summary": {"type": "string", "maxLength": 140},
                        "temporal_progression": {"type": "string", "maxLength": 140},
                        "detected_subjects": {"type": "array", "maxItems": 5, "items": {"type": "string", "maxLength": 24}},
                        "lighting_mood": {"type": "string", "maxLength": 40},
                        "shot_scale": {"type": "string", "maxLength": 32},
                        "narrative_beats": {"type": "array", "maxItems": 4, "items": {"type": "string", "maxLength": 64}},
                    },
                    "required": ["asset_id", "semantic_summary", "temporal_progression", "detected_subjects", "lighting_mood", "shot_scale"],
                },
            },
        },
        "required": ["detected_subject_domain", "semantic_overview", "story_order_hint", "clips"],
    }


def _enrich_human_trajectory(ci: ClipIntelligence, probe_path: Path, ts_list: list[int]) -> None:
    """Measure human segmentation trajectory and non-colliding safe overlay corners via AppContainer matte."""
    if not probe_path.is_file() or not ts_list:
        return
    try:
        from .matting import segment
        rgb = probe_path.read_bytes()
        frame_bytes = 256 * 144 * 3
        n = min(len(ts_list), len(rgb) // frame_bytes)
        if n < 2:
            return
        rgb = rgb[:n * frame_bytes]
        matte = segment(rgb, 256, 144, cuts=tuple(range(1, n)))
        alpha = matte.alpha
        plane = 256 * 144
        traj: list[dict[str, float]] = []
        corner_scores = {"top_left": 0.0, "top_right": 0.0, "bottom_left": 0.0, "bottom_right": 0.0}
        human_frames = 0
        for i in range(n):
            frame = alpha[i * plane:(i + 1) * plane]
            xs: list[int] = []
            ys: list[int] = []
            tl = tr = bl = br = 0
            for y in range(144):
                row = frame[y * 256:(y + 1) * 256]
                for x in range(256):
                    if row[x] >= 128:
                        xs.append(x)
                        ys.append(y)
                        if y < 64:
                            if x < 118:
                                tl += 1
                            elif x >= 138:
                                tr += 1
                        elif y >= 82:
                            if x < 118:
                                bl += 1
                            elif x >= 138:
                                br += 1
            corner_scores["top_left"] += tl / (64 * 118)
            corner_scores["top_right"] += tr / (64 * 118)
            corner_scores["bottom_left"] += bl / (62 * 118)
            corner_scores["bottom_right"] += br / (62 * 118)
            frac = len(xs) / plane
            if frac >= 0.025:
                human_frames += 1
                x0, x1 = min(xs) / 256.0, max(xs) / 256.0
                y0, y1 = min(ys) / 144.0, max(ys) / 144.0
                traj.append({
                    "ms": float(ts_list[i]),
                    "cx": round((x0 + x1) * 0.5, 3),
                    "cy": round((y0 + y1) * 0.5, 3),
                    "bw": round(max(0.05, x1 - x0), 3),
                    "bh": round(max(0.08, y1 - y0), 3),
                    "area": round(frac, 3),
                })
        ci.human_presence_fraction = round(human_frames / max(1, n), 3)
        if traj:
            ci.subject_trajectory = traj
            ranked = sorted(
                corner_scores.keys(),
                key=lambda k: (corner_scores[k] / n, 0 if k == ci.cleanest_overlay_zone else 1),
            )
            ci.free_safe_zones = ranked
            if corner_scores.get(ci.cleanest_overlay_zone, 0.0) / n > 0.08 and ranked:
                ci.cleanest_overlay_zone = ranked[0]
    except Exception:
        pass
    finally:
        probe_path.unlink(missing_ok=True)


def _enrich_whisper_transcript(ci: ClipIntelligence, wav_path: Path) -> None:
    """Run local Whisper speech transcription when embedded audio contains plausible speech."""
    if not wav_path.is_file():
        return
    try:
        if (
            ci.audio_telemetry.rms_dbfs <= -46.0
            or not 1000 <= ci.duration_ms <= 120000
            or wav_path.stat().st_size > 4_000_000
        ):
            return
        from .local_inference import transcribe
        res = transcribe(wav_path.read_bytes(), language="auto")
        words = [
            w for w in (res.get("words") or [])
            if str(w.get("text") or "").strip()
            and not str(w.get("text") or "").strip().startswith(("[", "("))
        ]
        if len(words) >= 2:
            ci.transcript_words = words
            ci.transcript_language = str(res.get("language") or "")
            ci.transcript_summary = " ".join(str(w["text"]).strip() for w in words[:48])[:280]
    except Exception:
        pass


def analyze_project_footage(
    *,
    assets: list[dict[str, Any]],
    scratch_dir: Path,
    ai_hub: AIProviderHub | None = None,
    user_prompt: str = "",
    multimodal_authorized: bool = True,
    local_dialogue: bool = False,
) -> FootageIntelligenceReport:
    """Execute temporal CV + audio telemetry + labeled filmstrip multimodal AI comprehension."""
    scratch_dir.mkdir(parents=True, exist_ok=True)
    spec_path = scratch_dir / "cv_input.json"
    script_path = scratch_dir / "run_cv.py"
    frames_dir = scratch_dir / "sampled_frames"

    normalized_assets = []
    for a in assets:
        src_path = a.get("path") or a.get("import_path") or a.get("source_path") or ""
        normalized_assets.append(
            {
                "asset_id": a["asset_id"],
                "path": str(src_path),
                "asset_kind": a.get("asset_kind", "video"),
                "duration_seconds": float(a.get("duration_seconds", 0.0)),
                "has_audio": bool(a.get("has_audio", False)),
            }
        )

    local_ai_active = bool(ai_hub is not None and getattr(ai_hub.config, "allow_local_qwen", False))
    spec_path.write_text(
        json.dumps(
            {
                "assets": normalized_assets,
                "local_dialogue": local_dialogue and len(normalized_assets) == 1,
                "keep_speech_wav": local_ai_active and os.environ.get("LEAFRAY_TEST_OFFLINE_AI") != "1",
                "frames_dir": str(frames_dir),
                "repo_root": str(Path(__file__).resolve().parents[2]),
            }
        ),
        encoding="utf-8",
    )
    script_path.write_text(_CV_AND_AUDIO_SCRIPT, encoding="utf-8")

    proc = subprocess.run(
        studio_python(str(script_path), str(spec_path)),
        capture_output=True, text=True, timeout=180, **SAFE_SUBPROCESS_KWARGS,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Footage CV subprocess failed ({proc.returncode}): {proc.stderr[:400]}")

    raw_cv = json.loads(proc.stdout)
    clips: list[ClipIntelligence] = []
    landscape_count = 0
    portrait_count = 0
    total_raw_ms = 0
    has_embedded_audio = False
    has_external_audio = False
    safe_zone_votes: dict[str, int] = {}

    for c in raw_cv.get("clips", []):
        best_wins = [ShotCandidate(**bw) for bw in c.get("best_windows", [])]
        atel_dict = dict(c.get("audio_telemetry") or {})
        swav = atel_dict.pop("speech_wav_path", None)
        atel = AudioTelemetry(**atel_dict)
        ci = ClipIntelligence(
            asset_id=c["asset_id"],
            path=c["path"],
            asset_kind=c["asset_kind"],
            duration_ms=c["duration_ms"],
            width=c["width"],
            height=c["height"],
            fps=c["fps"],
            has_audio=c["has_audio"],
            sharpness=c["sharpness"],
            exposure_luma=c["exposure_luma"],
            contrast_std=c["contrast_std"],
            motion_magnitude=c["motion_magnitude"],
            camera_shake_index=c["camera_shake_index"],
            camera_motion_class=c.get("camera_motion_class", "static"),
            flow_direction=c.get("flow_direction", "steady"),
            peak_action_ms=c.get("peak_action_ms", 0),
            cleanest_overlay_zone=c.get("cleanest_overlay_zone", "bottom_left"),
            color_warmth_rb_diff=c.get("color_warmth_rb_diff", 0.0),
            tracked_anchor_norm=[tuple(pt) for pt in c.get("tracked_anchor_norm", [])],
            dominant_hex=c.get("dominant_hex", []),
            cuts_ms=c.get("cuts_ms", []),
            recommended_in_ms=c["recommended_in_ms"],
            recommended_out_ms=c["recommended_out_ms"],
            best_windows=best_wins,
            sample_frame_paths=c.get("sample_frame_paths", []),
            filmstrip_grid_path=c.get("filmstrip_grid_path", ""),
            audio_telemetry=atel, samples=c.get("samples", []),
            usable_quality_score=c.get("usable_quality_score", 0.6),
        )
        mprobe = c.get("matte_probe_path")
        if mprobe and ci.asset_kind == "video" and (local_ai_active or os.environ.get("LEAFRAY_LOCAL_MATTE_SCAN") == "1"):
            _enrich_human_trajectory(ci, Path(mprobe), list(c.get("matte_probe_ts_ms") or []))
        elif mprobe:
            Path(mprobe).unlink(missing_ok=True)
        if swav and local_ai_active and not local_dialogue:
            _enrich_whisper_transcript(ci, Path(swav))
        elif swav:
            Path(swav).unlink(missing_ok=True)
        clips.append(ci)
        if ci.asset_kind == "audio":
            has_external_audio = True
        else:
            total_raw_ms += ci.duration_ms
            if ci.has_audio:
                has_embedded_audio = True
            safe_zone_votes[ci.cleanest_overlay_zone] = safe_zone_votes.get(ci.cleanest_overlay_zone, 0) + 1
            if ci.width >= ci.height and ci.width > 0:
                landscape_count += 1
            elif ci.height > ci.width:
                portrait_count += 1

    dominant_aspect = "9:16" if portrait_count > landscape_count else "16:9"
    global_safe_zone = max(safe_zone_votes, key=safe_zone_votes.get) if safe_zone_votes else "bottom_left"
    vision_provider = "ai_unavailable"
    vision_model = "opencv+scenedetect+librosa"
    domain = "general_visual_footage"
    overview = "Analyzed via multi-window optical flow, LK tracking, librosa audio telemetry, and edge saliency."
    story_potential = "Sequenced across early establish, peak action, and resolution windows."
    audio_env = "; ".join(
        f"{c.asset_id[-8:]}:{c.audio_telemetry.audio_character}(RMS={c.audio_telemetry.rms_dbfs}dB)"
        for c in clips if c.has_audio or c.asset_kind == "audio"
    ) or "Silent visual sources"
    notes: list[str] = []
    wave_sheet = str(raw_cv.get("waveform_sheet_path") or "")
    master_sheet = str(raw_cv.get("master_sheet_path") or "")
    audio_prev = str(raw_cv.get("audio_preview_wav") or "")
    story_order_hint: list[str] = []

    if ai_hub is not None:
        image_paths: list[Path] = []
        audio_paths: list[Path] = []
        frame_map_lines: list[str] = []
        visual_clips = [c for c in clips if c.asset_kind in ("video", "image")]
        if master_sheet and Path(master_sheet).is_file():
            image_paths.append(Path(master_sheet))
            second = frames_dir / "second_sheet.jpg"
            if second.is_file():
                image_paths.append(second)
            visual_clips = visual_clips[:12]
            frame_map_lines.append("Labeled stills and chronological filmstrips (samples only):")
            for vc in visual_clips:
                frame_map_lines.append(
                    f"  * asset_id={vc.asset_id}: dur={vc.duration_ms}ms, "
                    f"motion={vc.camera_motion_class} ({vc.flow_direction}), peak_action={vc.peak_action_ms}ms, "
                    f"safe_zone={vc.cleanest_overlay_zone}, audio={vc.audio_telemetry.audio_character}"
                )
        else:
            for vc in visual_clips:
                chosen = Path(vc.filmstrip_grid_path) if vc.filmstrip_grid_path else (Path(vc.sample_frame_paths[0]) if vc.sample_frame_paths else None)
                if chosen and chosen.is_file() and len(image_paths) < 7:
                    idx_img = len(image_paths)
                    image_paths.append(chosen)
                    frame_map_lines.append(
                        f"- asset_id={vc.asset_id}: chronological 2x2 filmstrip at image[{idx_img}], dur={vc.duration_ms}ms, "
                        f"motion={vc.camera_motion_class} ({vc.flow_direction}), peak_action={vc.peak_action_ms}ms, "
                        f"safe_zone={vc.cleanest_overlay_zone}, audio={vc.audio_telemetry.audio_character}"
                    )
        if wave_sheet and Path(wave_sheet).is_file() and len(image_paths) < 2 and not local_ai_active:
            image_paths.append(Path(wave_sheet))
            frame_map_lines.append(f"- audio_waveforms_and_onsets: image[{len(image_paths) - 1}]")
        if audio_prev and Path(audio_prev).is_file() and not local_ai_active:
            audio_paths.append(Path(audio_prev))

        if image_paths:
            trajectory_lines = []
            for vc in visual_clips:
                extra = []
                if vc.human_presence_fraction > 0:
                    extra.append(f"human_presence={vc.human_presence_fraction:.2f}, free_corners={vc.free_safe_zones[:2]}")
                if vc.transcript_summary:
                    extra.append(f"speech={vc.transcript_summary[:140]!r}")
                if extra:
                    trajectory_lines.append(f"  * {vc.asset_id}: " + "; ".join(extra))
            traj_block = ("Specialist measurements:\n" + "\n".join(trajectory_lines) + "\n") if trajectory_lines else ""
            prompt = (
                "You are LeafRay's Chief Multimodal & Temporal Footage Analyst.\n"
                "Inspect ALL labeled chronological strips in the attached contact sheet.\n"
                f"Optional User Prompt: {user_prompt!r}\n"
                "Media mapping:\n" + "\n".join(frame_map_lines) + "\n"
                + traj_block +
                "Audio summary:\n" + audio_env + "\n"
                "Describe only visible samples, timestamp the progression in seconds, flag uncertainty. Provide exact asset_ids in causal story_order_hint (setup/prep -> process -> climax action -> finished reveal) and describe real subjects, lighting mood, shot scale, temporal progression, and best narrative beats without inventing unseen objects."
            )
            vres = ai_hub.request_structured(
                task_kind="multimodal_footage_understanding",
                prompt=prompt,
                schema=_vision_schema(len(visual_clips), [vc.asset_id for vc in visual_clips]),
                image_paths=image_paths,
                audio_paths=audio_paths if audio_paths else None,
                prefer_antigravity=False,
                effort="medium",
                escalation_effort="low",
                multimodal_authorized=multimodal_authorized,
                max_output_tokens=512 if local_ai_active else 3600,
                temperature=0.2,
            )
            if vres.ok and vres.is_real_ai and vres.payload:
                vision_provider = vres.provider
                vision_model = vres.model
                domain = str(vres.payload.get("detected_subject_domain") or domain)
                overview = str(vres.payload.get("semantic_overview") or overview)
                story_potential = str(vres.payload.get("story_potential") or story_potential)
                audio_env = str(vres.payload.get("audio_environment") or audio_env)
                valid_ids = {vc.asset_id for vc in visual_clips}
                story_order_hint = [
                    str(x) for x in (vres.payload.get("story_order_hint") or []) if str(x) in valid_ids
                ]
                by_id = {str(item.get("asset_id")): item for item in vres.payload.get("clips", []) if isinstance(item, dict)}
                for vc in visual_clips:
                    m = by_id.get(vc.asset_id)
                    if m:
                        vc.semantic_summary = str(m.get("semantic_summary") or "")
                        vc.temporal_progression = str(m.get("temporal_progression") or "")
                        vc.detected_subjects = [str(s) for s in m.get("detected_subjects", [])][:8]
                        vc.lighting_mood = str(m.get("lighting_mood") or "")
                        vc.shot_scale = str(m.get("shot_scale") or "")
                        vc.narrative_beats = [str(b) for b in m.get("narrative_beats", [])][:6]
            else:
                notes.append(f"AI vision unavailable ({vres.error_detail[:240]}); retained classical CV/audio telemetry.")

    return FootageIntelligenceReport(
        clips=clips,
        dominant_aspect_ratio=dominant_aspect,
        total_raw_video_ms=total_raw_ms,
        has_embedded_dialogue_or_audio=has_embedded_audio,
        has_external_audio_assets=has_external_audio,
        vision_provider=vision_provider,
        vision_model=vision_model,
        detected_subject_domain=domain,
        semantic_overview=overview,
        story_potential=story_potential,
        audio_environment=audio_env,
        recommended_global_safe_zone=global_safe_zone,
        audio_waveform_sheet_path=wave_sheet,
        master_sheet_path=master_sheet,
        story_order_hint=story_order_hint,
        notes=notes,
    )
