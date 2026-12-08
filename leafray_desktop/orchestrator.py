"""Authoritative worker-backed coordinator for LeafRay's autonomous production pipeline."""

import json
import time
from typing import Any

from PySide6.QtCore import QObject, QSettings, QTimer, Signal

from .bridge import WorkerBridge


class AutonomousRunCoordinator(QObject):
    """Drives supported local production stages automatically via WorkerBridge IPC.

    States:
      idle | running | succeeded | failed | cancelled | blocked_capability
    """

    state_changed = Signal(dict)
    project_data_dirty = Signal(str)

    def __init__(self, bridge: WorkerBridge, data_root_key: str, parent: QObject | None = None):
        super().__init__(parent)
        self._bridge = bridge
        self._store_key = f"ag01_run_{abs(hash(data_root_key))}"
        self._settings = QSettings("LeafRay", "LeafRayStudio")
        self._run: dict[str, Any] = self._default_state()
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(450)
        self._poll_timer.timeout.connect(self._tick)
        self._busy_step = False

    def _default_state(self) -> dict[str, Any]:
        return {
            "status": "idle",
            "project_id": None,
            "aspect_ratio": "9:16",
            "mode": "edit",
            "template_id": "ai-auto-director",
            "quality_preset": "standard",
            "prompt": "",
            "headline": "Ready to create",
            "current_stage_key": "",
            "error_message": None,
            "stages": self._build_stage_list(),
            "pending_proxy_assets": [],
            "pending_analysis_assets": [],
            "active_job_id": None,
            "active_job_kind": None,
            "timeline_id": None,
            "timeline_revision": None,
            "artifact": None,
            "artifact_path": None,
            "decisions": [],
            "started_at": 0.0,
        }

    @staticmethod
    def _build_stage_list() -> list[dict[str, str]]:
        return [
            {"key": "media_prep", "title": "Stage 01 · Media preparation", "status": "pending", "note": "Import validation & 540p edit proxies"},
            {"key": "footage_intel", "title": "Stage 02 · Footage intelligence", "status": "pending", "note": "AppContainer shots, motion & audio dBFS"},
            {"key": "niche_intel", "title": "Stage 03 · Niche intelligence", "status": "planned", "note": "Automatic niche inference pending Codex model"},
            {"key": "direction_edit", "title": "Stage 04–05 · Direction & sequence assembly", "status": "pending", "note": "Template-guided sequence & transition build"},
            {"key": "vfx_audio_cap", "title": "Stage 06–08 · Motion VFX, audio mix & captions", "status": "planned", "note": "Kinetic graphics, Whisper & mastering pending"},
            {"key": "qc", "title": "Stage 09 · Automated creative quality control", "status": "planned", "note": "Autonomous QC loop pending Codex evaluator"},
            {"key": "render", "title": "Stage 10 · Hardware QSV / CPU final render", "status": "pending", "note": "Sandboxed FFmpeg encode & SHA-256 export"},
            {"key": "delivery", "title": "Stage 11 · Deliverables, SEO & YouTube", "status": "planned", "note": "Thumbnails/SEO/publishing integration pending"},
        ]

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._run))

    def _save_run(self) -> None:
        self._settings.setValue(self._store_key, json.dumps(self._run))

    def _emit(self) -> None:
        self._save_run()
        self.state_changed.emit(self.snapshot())

    def _set_stage(self, key: str, status: str, note: str | None = None) -> None:
        for st in self._run["stages"]:
            if st["key"] == key:
                st["status"] = status
                if note:
                    st["note"] = note
                break

    def start_production(
        self,
        *,
        project_id: str,
        intent: dict[str, Any],
        mode: str,
        assets: list[dict[str, Any]],
    ) -> None:
        """Start an automatic end-to-end production run with duplicate-run prevention."""
        if self._run["status"] == "running":
            return

        self._poll_timer.stop()
        self._run = self._default_state()
        self._run["project_id"] = project_id
        self._run["aspect_ratio"] = intent.get("aspect_ratio", "16:9")
        self._run["mode"] = mode
        self._run["template_id"] = intent.get("template_id", "ai-auto-director")
        self._run["quality_preset"] = intent.get("render_quality_preset", "standard")
        self._run["prompt"] = intent.get("prompt", "")
        self._run["started_at"] = time.time()

        # Persist creative brief via authoritative worker IPC
        self._bridge.call_sync("project_save_brief", {"project_id": project_id, "intent": intent})

        # Honest capability gate for Generate a Video when no source clips exist
        if mode == "generate" and not assets:
            self._run["status"] = "blocked_capability"
            self._run["current_stage_key"] = "direction_edit"
            self._run["headline"] = "Generative video synthesis is not yet available"
            self._run["error_message"] = (
                "No uploaded footage was provided and local generative video synthesis requires a future Codex backend model. "
                "Switch to 'Edit My Footage' and upload clips to produce a real video automatically today, or save this brief for future generation."
            )
            self._set_stage("media_prep", "failed", "Generative synthesis requires footage or upcoming model")
            self._run["decisions"] = [
                "Saved generation prompt and aspect ratio into local project brief (Schema v6).",
                "Blocked before rendering because generative video synthesis engine is not installed.",
            ]
            self._emit()
            return

        if not assets:
            self._run["status"] = "failed"
            self._run["headline"] = "Add at least one video or image clip"
            self._run["error_message"] = "Upload footage, images, or audio before starting production."
            self._set_stage("media_prep", "failed", "No media assets uploaded")
            self._emit()
            return

        usable_visual = [a for a in assets if a["asset_kind"] in ("video", "image")]
        if not usable_visual:
            self._run["status"] = "failed"
            self._run["headline"] = "Audio-only inputs cannot form a video sequence"
            self._run["error_message"] = "Upload at least one video clip or image to accompany your audio track."
            self._set_stage("media_prep", "failed", "Missing visual media")
            self._emit()
            return

        self._run["status"] = "running"
        self._run["current_stage_key"] = "media_prep"
        self._run["headline"] = "Preparing your media..."
        self._run["pending_proxy_assets"] = [
            a["asset_id"] for a in usable_visual if a["asset_kind"] == "video" and not a.get("proxy")
        ]
        self._run["pending_analysis_assets"] = [a["asset_id"] for a in usable_visual]
        self._run["decisions"] = [
            f"Format: {self._run['aspect_ratio']} · Template: {self._run['template_id']}",
            f"Queued {len(usable_visual)} visual asset(s) for local AppContainer inspection and timeline assembly.",
        ]
        if intent.get("niche") and intent["niche"] != "General Creator":
            self._set_stage("niche_intel", "succeeded", f"Using provided niche override: {intent['niche']}")
            self._run["decisions"].append(f"Applied niche override: {intent['niche']}")

        self._set_stage("media_prep", "running", f"Checking {len(assets)} uploaded asset(s)")
        self._emit()
        self._poll_timer.start()
        QTimer.singleShot(40, self._tick)

    def _transition_kind_for_template(self, template_id: str) -> tuple[str, int]:
        if template_id in ("cinematic", "documentary", "restaurant-food", "commercial-ads"):
            return "fade", 300
        if template_id in ("podcast", "educational", "personal-branding"):
            return "dissolve", 250
        return "hard_cut", 0

    def _tick(self) -> None:
        if self._busy_step or self._run["status"] != "running" or not self._bridge.is_connected:
            return
        self._busy_step = True
        try:
            pid = self._run["project_id"]
            if not pid:
                return

            # Stage 01: Proxy preparation (sequential async calls via sync IPC inside tick? Keep responsive!)
            proxies: list[str] = self._run["pending_proxy_assets"]
            if proxies:
                aid = proxies.pop(0)
                self._run["headline"] = "Preparing 540p edit proxy..."
                self._emit()
                try:
                    self._bridge.call_sync("media_generate_proxy", {"project_id": pid, "asset_id": aid})
                except Exception as exc:
                    self._fail(f"Proxy generation failed: {exc}", stage_key="media_prep")
                    return
                if not proxies:
                    self._set_stage("media_prep", "succeeded", "All clips validated and proxies cached")
                self._emit()
                return

            self._set_stage("media_prep", "succeeded", "Media verified in local store")

            # If a worker job (analysis or render) is active, poll authoritative status cleanly
            active_jid = self._run.get("active_job_id")
            if active_jid:
                job = self._bridge.call_sync("job_get", {"project_id": pid, "job_id": active_jid})["job"]
                kind = self._run.get("active_job_kind")
                pct = int(round(job.get("progress", 0.0) * 100))
                if job["status"] in ("queued", "running", "blocked", "cancellation_requested"):
                    if kind == "analysis":
                        self._run["headline"] = f"Understanding your footage... ({pct}%)"
                        self._set_stage("footage_intel", "running", f"AppContainer visual & audio analysis ({pct}%)")
                    else:
                        self._run["headline"] = f"Rendering your finished video... ({pct}%)"
                        self._set_stage("render", "running", f"Intel QSV / CPU encoding ({pct}%)")
                    self._emit()
                    return

                self._run["active_job_id"] = None
                self._run["active_job_kind"] = None
                if job["status"] == "cancelled":
                    self._run["status"] = "cancelled"
                    self._run["headline"] = "Production cancelled"
                    self._set_stage("render" if kind == "render" else "footage_intel", "cancelled", "Cancelled by user")
                    self._poll_timer.stop()
                    self._emit()
                    self.project_data_dirty.emit(pid)
                    return

                if job["status"] == "failed":
                    msg = job.get("error_message") or "Worker task failed"
                    self._fail(msg, stage_key="render" if kind == "render" else "footage_intel")
                    return

                # Succeeded
                if kind == "analysis":
                    aid = (job.get("result") or {}).get("analysis_id")
                    if aid:
                        rep = self._bridge.call_sync("analysis_get", {"project_id": pid, "analysis_id": aid})["report"]
                        shots = len((rep.get("visual") or {}).get("shots", []))
                        self._run["decisions"].append(
                            f"Analyzed clip ({shots} shot{'s' if shots != 1 else ''}, semantic person/object recognition pending Codex)."
                        )
                elif kind == "render":
                    art_id = (job.get("result") or {}).get("artifact_id")
                    self._finalize_delivery(pid, art_id)
                    return

            # Stage 02: Submit next un-analyzed clip
            pending_ana: list[str] = self._run["pending_analysis_assets"]
            if pending_ana:
                self._run["current_stage_key"] = "footage_intel"
                self._run["headline"] = "Understanding your footage..."
                existing = self._bridge.call_sync("analysis_list", {"project_id": pid}).get("analyses", [])
                analyzed_assets = {r["asset_id"] for r in existing}
                while pending_ana:
                    aid = pending_ana.pop(0)
                    if aid in analyzed_assets:
                        self._run["decisions"].append("Reused cached source-clock footage analysis.")
                        continue
                    job = self._bridge.call_sync(
                        "analysis_submit",
                        {"project_id": pid, "asset_id": aid, "sampling": "standard"},
                    )["job"]
                    self._run["active_job_id"] = job["job_id"]
                    self._run["active_job_kind"] = "analysis"
                    self._set_stage("footage_intel", "running", "Inspecting shots & audio loudness")
                    self._emit()
                    return

            self._set_stage("footage_intel", "succeeded", "Shot & audio measurements cached (semantic labels planned)")

            # Stage 04-05: Construct production sequence automatically
            if not self._run.get("timeline_id"):
                self._run["current_stage_key"] = "direction_edit"
                self._run["headline"] = "Constructing the video sequence..."
                self._set_stage("direction_edit", "running", "Creating adaptive timeline")
                self._emit()

                assets = self._bridge.call_sync("media_list", {"project_id": pid}).get("assets", [])
                visuals = [a for a in assets if a["asset_kind"] in ("video", "image")]
                audios = [a for a in assets if a["asset_kind"] == "audio"]
                t_kind, t_ms = self._transition_kind_for_template(self._run["template_id"])

                tl_name = f"Auto · {'Vertical' if self._run['aspect_ratio'] == '9:16' else 'Landscape'}"
                tl = self._bridge.call_sync(
                    "timeline_create",
                    {
                        "project_id": pid,
                        "name": tl_name,
                        "aspect_ratio": self._run["aspect_ratio"],
                        "fps": 30,
                    },
                )["timeline"]

                for idx, asset in enumerate(visuals):
                    params: dict[str, Any] = {
                        "project_id": pid,
                        "timeline_id": tl["timeline_id"],
                        "expected_revision": tl["revision"],
                        "asset_id": asset["asset_id"],
                        "scale_mode": "fit",
                    }
                    if idx > 0 and t_kind != "hard_cut":
                        params["transition_kind"] = t_kind
                        params["transition_ms"] = t_ms
                    tl = self._bridge.call_sync("timeline_add_clip", params)["timeline"]

                for aud in audios[:1]:
                    tl = self._bridge.call_sync(
                        "timeline_add_clip",
                        {
                            "project_id": pid,
                            "timeline_id": tl["timeline_id"],
                            "expected_revision": tl["revision"],
                            "asset_id": aud["asset_id"],
                            "audio_track": True,
                            "volume": 0.9,
                        },
                    )["timeline"]

                self._run["timeline_id"] = tl["timeline_id"]
                self._run["timeline_revision"] = tl["revision"]
                self._run["decisions"].append(
                    f"Constructed {len(visuals)}-clip sequence in {self._run['aspect_ratio']} "
                    f"({t_kind.replace('_', ' ')} transitions)."
                )
                self._set_stage("direction_edit", "succeeded", f"Sequence v{tl['revision']} compiled cleanly")

            # Stage 10: Launch final render job (preview or final based on preset, default final/standard)
            self._run["current_stage_key"] = "render"
            self._run["headline"] = "Preparing your finished video..."
            render_mode = "preview" if self._run["quality_preset"] == "preview" else "final"
            rjob = self._bridge.call_sync(
                "timeline_render",
                {
                    "project_id": pid,
                    "timeline_id": self._run["timeline_id"],
                    "mode": render_mode,
                    "revision": self._run["timeline_revision"],
                },
            )["job"]
            self._run["active_job_id"] = rjob["job_id"]
            self._run["active_job_kind"] = "render"
            self._set_stage("render", "running", f"Encoding {render_mode} master inside AppContainer")
            self._emit()
            self.project_data_dirty.emit(pid)
        except Exception as exc:
            self._fail(str(exc), stage_key=self._run.get("current_stage_key") or "render")
        finally:
            self._busy_step = False

    def _finalize_delivery(self, project_id: str, artifact_id: str | None) -> None:
        self._poll_timer.stop()
        arts = self._bridge.call_sync("artifact_list", {"project_id": project_id}).get("artifacts", [])
        art = next((a for a in arts if a["artifact_id"] == artifact_id), arts[0] if arts else None)
        if not art:
            self._fail("Rendered output artifact was not registered.", stage_key="render")
            return
        src = self._bridge.call_sync(
            "artifact_preview_path",
            {"project_id": project_id, "artifact_id": art["artifact_id"]},
        )
        self._run["artifact"] = art
        self._run["artifact_path"] = src["path"]
        self._run["status"] = "succeeded"
        self._run["current_stage_key"] = "delivery"
        self._run["headline"] = "Your finished video is ready"
        self._set_stage("render", "succeeded", f"Published locally ({art['width']}×{art['height']} · {art.get('encoder', 'H.264')})")
        self._emit()
        self.project_data_dirty.emit(project_id)

    def _fail(self, message: str, *, stage_key: str) -> None:
        self._poll_timer.stop()
        self._run["status"] = "failed"
        self._run["active_job_id"] = None
        self._run["error_message"] = message
        self._run["headline"] = "Production encountered an issue"
        self._set_stage(stage_key, "failed", message[:110])
        self._emit()

    def cancel_production(self) -> None:
        if self._run["status"] != "running":
            return
        jid = self._run.get("active_job_id")
        pid = self._run.get("project_id")
        if jid and pid:
            try:
                self._bridge.call_sync("job_cancel", {"project_id": pid, "job_id": jid})
                self._run["headline"] = "Cancelling active worker task..."
                self._emit()
                return
            except Exception:
                pass
        self._poll_timer.stop()
        self._run["status"] = "cancelled"
        self._run["headline"] = "Production cancelled"
        self._set_stage(self._run.get("current_stage_key") or "media_prep", "cancelled", "Cancelled cleanly")
        self._emit()

    def reset_to_idle(self) -> None:
        self._poll_timer.stop()
        self._run = self._default_state()
        self._emit()

    def recover_on_startup(self) -> None:
        """Restore persisted production state and reconcile against authoritative worker SQLite state."""
        raw = str(self._settings.value(self._store_key, "") or "").strip()
        if not raw:
            return
        try:
            saved = json.loads(raw)
        except Exception:
            return
        if not isinstance(saved, dict) or not saved.get("project_id"):
            return
        self._run = saved
        pid = saved["project_id"]

        if not self._bridge.is_connected:
            return
        try:
            jobs = self._bridge.call_sync("job_list", {"project_id": pid, "limit": 40}).get("jobs", [])
        except Exception:
            return

        jid = self._run.get("active_job_id")
        if self._run.get("status") == "running":
            match = next((j for j in jobs if j["job_id"] == jid), None) if jid else None
            if match and match["status"] == "succeeded" and self._run.get("active_job_kind") == "render":
                self._run["active_job_id"] = None
                self._finalize_delivery(pid, (match.get("result") or {}).get("artifact_id"))
                return
            if match and match["status"] in ("failed", "cancelled", "interrupted"):
                self._fail(match.get("error_message") or f"Job {match['status']} before shutdown.", stage_key="render")
                return
            # Resume polling loop cleanly
            self._poll_timer.start()
        elif self._run.get("status") == "succeeded" and self._run.get("artifact"):
            try:
                src = self._bridge.call_sync(
                    "artifact_preview_path",
                    {"project_id": pid, "artifact_id": self._run["artifact"]["artifact_id"]},
                )
                self._run["artifact_path"] = src["path"]
            except Exception:
                self._run = self._default_state()
        self.state_changed.emit(self.snapshot())
