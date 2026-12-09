"""Deep Footage Intelligence: Classical CV + Spatial Saliency + LK Tracking + AI Vision.

Computes PySceneDetect cuts, Farneback optical flow camera movement classification,
3x3 spatial edge-saliency safe overlay zones, Lucas-Kanade tracked anchor paths,
color temperature & exposure diagnostics, and multimodal understanding strictly via
Gemini 3.8 Flash (with honest Antigravity escalation on transient 503s).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess
from typing import Any

from leafray_stack.engines.python import PY_ENV_PYTHON, SAFE_SUBPROCESS_KWARGS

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
    cleanest_overlay_zone: str = "bottom_left"
    color_warmth_rb_diff: float = 0.0
    tracked_anchor_norm: list[tuple[float, float]] = field(default_factory=list)
    dominant_hex: list[str] = field(default_factory=list)
    cuts_ms: list[int] = field(default_factory=list)
    recommended_in_ms: int = 0
    recommended_out_ms: int = 0
    best_windows: list[ShotCandidate] = field(default_factory=list)
    sample_frame_paths: list[str] = field(default_factory=list)
    semantic_summary: str = ""
    detected_subjects: list[str] = field(default_factory=list)
    lighting_mood: str = ""
    shot_scale: str = ""
    usable_quality_score: float = 0.5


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
    recommended_global_safe_zone: str = "bottom_left"
    notes: list[str] = field(default_factory=list)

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
            "recommended_global_safe_zone": self.recommended_global_safe_zone,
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
                    "cleanest_overlay_zone": c.cleanest_overlay_zone,
                    "color_warmth_rb_diff": round(c.color_warmth_rb_diff, 3),
                    "dominant_hex": c.dominant_hex,
                    "cuts_ms": c.cuts_ms,
                    "recommended_in_ms": c.recommended_in_ms,
                    "recommended_out_ms": c.recommended_out_ms,
                    "usable_quality_score": round(c.usable_quality_score, 3),
                    "semantic_summary": c.semantic_summary,
                    "detected_subjects": c.detected_subjects,
                    "lighting_mood": c.lighting_mood,
                    "shot_scale": c.shot_scale,
                }
                for c in self.clips
            ],
        }


_CV_SUBPROCESS_SCRIPT = r'''
import json, pathlib, sys
import av, cv2, numpy as np
from scenedetect import SceneManager, open_video
from scenedetect.detectors import ContentDetector

spec = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
out_dir = pathlib.Path(spec["frames_dir"])
out_dir.mkdir(parents=True, exist_ok=True)
results = []

def extract_palette(bgr_img, k=4):
    small = cv2.resize(bgr_img, (96, 54), interpolation=cv2.INTER_AREA).reshape(-1, 3).astype(np.float32)
    _, labels, centers = cv2.kmeans(
        small, k, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0), 2, cv2.KMEANS_PP_CENTERS
    )
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    return [f"#{int(max(0,min(255,round(centers[i][2])))):02X}{int(max(0,min(255,round(centers[i][1])))):02X}{int(max(0,min(255,round(centers[i][0])))):02X}" for i in order]

def cleanest_corner_zone(gray_img):
    # Compute Sobel edge energy per corner quadrant to avoid covering focal subjects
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
        "cleanest_overlay_zone": "bottom_left", "color_warmth_rb_diff": 0.0,
        "tracked_anchor_norm": [], "dominant_hex": [], "cuts_ms": [],
        "recommended_in_ms": 0, "recommended_out_ms": 0,
        "sample_frame_paths": [], "usable_quality_score": 0.6, "best_windows": [],
    }
    if kind == "audio" or not p.is_file():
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
            cv2.imwrite(str(thumb), cv2.resize(img, (min(w, 640), max(2, int(round(h * min(w, 640) / w)))), interpolation=cv2.INTER_AREA), [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            info["sample_frame_paths"] = [str(thumb)]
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
        sm.add_detector(ContentDetector(threshold=27.0, min_scene_len=12))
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
    sample_count = min(20, max(8, info["duration_ms"] // 500))
    indices = sorted({int(round(i * (total_frames - 1) / max(1, sample_count - 1))) for i in range(sample_count)})
    frame_scores = []
    prev_small = None
    prev_vec = None
    mid_frame = None
    lk_pts = None
    tracked_norm = []
    zone_votes = {}
    warmth_vals = []
    key_indices = {indices[len(indices) // 6], indices[len(indices) // 2], indices[(len(indices) * 5) // 6]}

    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, bgr = cap.read()
        if not ok or bgr is None:
            continue
        ts_ms = int(round((idx / max(1.0, fps)) * 1000.0))
        sw = 320
        sh = max(2, int(round(bgr.shape[0] * sw / bgr.shape[1])))
        small = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        luma = float(gray.mean() / 255.0)
        cstd = float(gray.std() / 255.0)
        warmth_vals.append(float((small[...,2].mean() - small[...,0].mean()) / 255.0))
        z = cleanest_corner_zone(gray)
        zone_votes[z] = zone_votes.get(z, 0) + 1

        flow_mag = 0.0
        shake = 0.0
        if prev_small is not None:
            flow = cv2.calcOpticalFlowFarneback(prev_small, gray, None, 0.5, 2, 11, 2, 5, 1.1, 0)
            mag = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
            flow_mag = float(np.percentile(mag, 75))
            mean_vec = (float(flow[..., 0].mean()), float(flow[..., 1].mean()))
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
        q_score = max(0.05, min(1.0, (min(sharp / 450.0, 1.0) * 0.42 + min(cstd / 0.25, 1.0) * 0.30 + min(flow_mag / 3.0, 0.35) * 0.28 - exp_pen * 0.35 - shake * 0.35 - black_pen)))
        frame_scores.append((ts_ms, sharp, luma, cstd, flow_mag, shake, q_score))

        if idx in key_indices or (idx == indices[len(indices) // 2]):
            if idx == indices[len(indices) // 2]:
                mid_frame = bgr
            thumb = out_dir / f"{aid}_f{len(info['sample_frame_paths'])}.jpg"
            tw = min(640, bgr.shape[1])
            th = max(2, int(round(bgr.shape[0] * tw / bgr.shape[1])))
            cv2.imwrite(str(thumb), cv2.resize(bgr, (tw, th), interpolation=cv2.INTER_AREA), [int(cv2.IMWRITE_JPEG_QUALITY), 82])
            info["sample_frame_paths"].append(str(thumb))
    cap.release()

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

        if info["camera_shake_index"] > 0.28:
            info["camera_motion_class"] = "handheld"
        elif info["motion_magnitude"] > 1.4:
            info["camera_motion_class"] = "pan"
        elif info["motion_magnitude"] > 0.45:
            info["camera_motion_class"] = "smooth_glide"
        else:
            info["camera_motion_class"] = "static"

        target_win_ms = min(max(2400, int(info["duration_ms"] * 0.65)), 5500)
        best_avg = -1.0
        best_pair = (min(300, info["duration_ms"] // 6), min(info["duration_ms"], target_win_ms))
        for i in range(len(frame_scores)):
            start_ms = frame_scores[i][0]
            if info["duration_ms"] - start_ms < 2200:
                continue
            vals = [x[6] for x in frame_scores if start_ms <= x[0] <= start_ms + target_win_ms]
            if not vals:
                continue
            avg_q = sum(vals) / len(vals)
            if 250 <= start_ms <= max(400, info["duration_ms"] - target_win_ms - 250):
                avg_q += 0.03
            if avg_q > best_avg:
                best_avg = avg_q
                best_pair = (start_ms, min(info["duration_ms"], start_ms + target_win_ms))
        info["recommended_in_ms"], info["recommended_out_ms"] = int(best_pair[0]), int(best_pair[1])
        info["best_windows"] = [{
            "start_ms": int(best_pair[0]),
            "end_ms": int(best_pair[1]),
            "duration_ms": int(best_pair[1] - best_pair[0]),
            "motion_score": round(info["motion_magnitude"], 3),
            "sharpness_score": round(info["sharpness"], 1),
            "exposure_luma": round(info["exposure_luma"], 3),
            "quality_score": round(float(best_avg), 3),
            "is_usable": float(best_avg) >= 0.25,
            "notes": "highest_sharpness_motion_window",
        }]
    else:
        info["recommended_in_ms"] = 0
        info["recommended_out_ms"] = min(info["duration_ms"], 4500)

    results.append(info)

print(json.dumps({"clips": results}))
'''


def _vision_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "detected_subject_domain": {"type": "string"},
            "semantic_overview": {"type": "string"},
            "clips": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "asset_id": {"type": "string"},
                        "semantic_summary": {"type": "string"},
                        "detected_subjects": {"type": "array", "items": {"type": "string"}},
                        "lighting_mood": {"type": "string"},
                        "shot_scale": {"type": "string"},
                        "recommended_use": {"type": "string"},
                    },
                    "required": ["asset_id", "semantic_summary", "detected_subjects", "lighting_mood", "shot_scale"],
                },
            },
        },
        "required": ["detected_subject_domain", "semantic_overview", "clips"],
    }


def analyze_project_footage(
    *,
    assets: list[dict[str, Any]],
    scratch_dir: Path,
    ai_hub: AIProviderHub | None = None,
    user_prompt: str = "",
) -> FootageIntelligenceReport:
    """Execute deterministic CV/saliency/LK-tracking analysis + Gemini 3.8 Flash Vision."""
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

    spec_path.write_text(json.dumps({"assets": normalized_assets, "frames_dir": str(frames_dir)}), encoding="utf-8")
    script_path.write_text(_CV_SUBPROCESS_SCRIPT, encoding="utf-8")

    proc = subprocess.run(
        [str(PY_ENV_PYTHON), "-B", str(script_path), str(spec_path)],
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
            cleanest_overlay_zone=c.get("cleanest_overlay_zone", "bottom_left"),
            color_warmth_rb_diff=c.get("color_warmth_rb_diff", 0.0),
            tracked_anchor_norm=[tuple(pt) for pt in c.get("tracked_anchor_norm", [])],
            dominant_hex=c.get("dominant_hex", []),
            cuts_ms=c.get("cuts_ms", []),
            recommended_in_ms=c["recommended_in_ms"],
            recommended_out_ms=c["recommended_out_ms"],
            best_windows=best_wins,
            sample_frame_paths=c.get("sample_frame_paths", []),
            usable_quality_score=c.get("usable_quality_score", 0.6),
        )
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
    vision_model = "opencv+scenedetect"
    domain = "general_visual_footage"
    overview = "Analyzed via classical sharpness, Farneback optical flow, LK tracking, and edge-saliency telemetry."
    notes: list[str] = []

    if ai_hub is not None:
        image_paths: list[Path] = []
        frame_map_lines: list[str] = []
        visual_clips = [c for c in clips if c.asset_kind in ("video", "image") and c.sample_frame_paths]
        budget = 8
        per_clip = max(1, min(2, budget // max(1, len(visual_clips))))
        for vc in visual_clips:
            chosen = vc.sample_frame_paths[:per_clip]
            start_idx = len(image_paths)
            for p_str in chosen:
                image_paths.append(Path(p_str))
            end_idx = len(image_paths) - 1
            frame_map_lines.append(
                f"- asset_id={vc.asset_id}: images[{start_idx}..{end_idx}], dur={vc.duration_ms}ms, "
                f"motion={vc.camera_motion_class}, safe_zone={vc.cleanest_overlay_zone}, luma={vc.exposure_luma:.2f}"
            )

        if image_paths:
            prompt = (
                "You are LeafRay's Multimodal Footage Analyst.\n"
                "Inspect these sampled keyframes from raw uploaded footage clips.\n"
                f"Optional User Prompt: {user_prompt!r}\n"
                "Image mapping:\n" + "\n".join(frame_map_lines) + "\n"
                "Identify accurately what is visible in each clip (objects, setting, actions, camera scale, lighting mood), "
                "temporal narrative potential, and subject domain without inventing unseen details."
            )
            vres = ai_hub.request_structured(
                task_kind="multimodal_footage_understanding",
                prompt=prompt,
                schema=_vision_schema(),
                image_paths=image_paths,
                prefer_antigravity=False,
                max_output_tokens=1600,
                temperature=0.2,
            )
            if vres.ok and vres.is_real_ai and vres.payload:
                vision_provider = vres.provider
                vision_model = vres.model
                domain = str(vres.payload.get("detected_subject_domain") or domain)
                overview = str(vres.payload.get("semantic_overview") or overview)
                by_id = {str(item.get("asset_id")): item for item in vres.payload.get("clips", []) if isinstance(item, dict)}
                for vc in visual_clips:
                    m = by_id.get(vc.asset_id)
                    if m:
                        vc.semantic_summary = str(m.get("semantic_summary") or "")
                        vc.detected_subjects = [str(s) for s in m.get("detected_subjects", [])][:8]
                        vc.lighting_mood = str(m.get("lighting_mood") or "")
                        vc.shot_scale = str(m.get("shot_scale") or "")
            else:
                notes.append(f"AI vision unavailable ({vres.error_detail[:120]}); retained classical CV telemetry.")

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
        recommended_global_safe_zone=global_safe_zone,
        notes=notes,
    )
