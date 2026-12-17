"""Presentation adapter for the worker-owned production graph."""

from copy import deepcopy
import secrets
from typing import Any

from PySide6.QtCore import QObject, QTimer, Signal

from leafray_worker.production import MAX_ASSETS
from .bridge import WorkerBridge


STAGES = (
    ("media", "Media preparation", "Project sources verified during analysis"),
    ("analysis", "Footage analysis", "Shots, motion, visual quality and audio activity"),
    ("edit", "Creative direction and editing", "Template policy and a revisioned timeline"),
    ("preview", "Preview inspection", "Bounded render and technical checks"),
    ("render", "Final rendering and inspection", "Local H.264/AAC encoding, audio and video checks"),
    ("delivery", "Local delivery", "Verified video in Output History"),
)
PHASES = {
    "footage_analysis": ("analysis", "Analyzing footage"),
    "waiting_for_render": ("edit", "Waiting for the renderer"),
    "creative_direction": ("edit", "Building an editable timeline"),
    "rendering_preview": ("preview", "Rendering and checking preview"),
    "refining_preview": ("preview", "Retrying preview with simpler edits"),
    "rendering": ("render", "Rendering video"),
    "checking_export": ("render", "Checking the export"),
}
TRANSIENT = frozenset({"DATABASE_ERROR", "TASK_TIMEOUT"})


class AutonomousRunCoordinator(QObject):
    """Submit one job and display stage state from authenticated worker IPC."""

    state_changed = Signal(dict)
    project_data_dirty = Signal(str)

    def __init__(self, bridge: WorkerBridge, parent: QObject | None = None):
        super().__init__(parent)
        self._bridge = bridge
        self._project_id: str | None = None
        self._epoch = 0
        self._checking = False
        self._cancel_pending = False
        self._run = self._idle()
        self._last_emitted: dict | None = None
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(450)
        self._poll_timer.timeout.connect(self._poll)

    def _idle(self) -> dict[str, Any]:
        return {
            "status": "idle", "project_id": self._project_id, "aspect_ratio": "16:9",
            "headline": "Ready to create", "current_stage_key": "media", "progress": 0,
            "preview_only": False,
            "error_message": None, "active_job_id": None, "timeline_id": None,
            "timeline_revision": None, "artifact": None, "artifact_path": None,
            "stages": self._stages("media", "pending"), "decisions": [],
        }

    @staticmethod
    def _stages(current: str, status: str, *, preview_only: bool = False) -> list[dict]:
        reached = False
        stages = []
        for key, title, note in STAGES:
            if key == current:
                state = status
                reached = True
            else:
                state = "pending" if reached else "succeeded"
            if preview_only and key == "preview":
                state = "skipped"
                note = "A validated preview is the requested output"
            if preview_only and key == "render":
                title = "Preview rendering and inspection"
            stages.append({"key": key, "title": title, "status": state, "note": note})
        return stages

    def snapshot(self) -> dict:
        return deepcopy(self._run)

    def _emit(self) -> None:
        if self._run != self._last_emitted:
            self._last_emitted = self.snapshot()
            self.state_changed.emit(self.snapshot())

    def _reset(self) -> None:
        self._epoch += 1
        self._checking = False
        self._cancel_pending = False
        self._poll_timer.stop()
        self._run = self._idle()

    def reset_to_idle(self) -> None:
        if self._run["status"] != "running":
            self._reset()
            self._emit()

    def show_project(self, project_id: str | None) -> None:
        if self._project_id == project_id:
            return
        self._project_id = project_id
        self._reset()
        self._emit()
        if project_id is None:
            return
        epoch = self._epoch

        def latest(status: dict) -> None:
            if self._epoch == epoch and status["job"] is not None:
                self._apply_status(status)

        self._bridge.call_async("production_latest", {"project_id": project_id}, latest)

    def start_production(
        self, *, project_id: str, intent: dict, mode: str, assets: list[dict],
        approved_external_review: bool = False,
    ) -> None:
        if self._project_id == project_id and self._run["status"] == "running":
            return
        self._project_id = project_id
        self._reset()
        self._run["aspect_ratio"] = intent["aspect_ratio"]
        self._run["preview_only"] = intent.get("render_quality_preset") == "preview"
        if mode == "generate":
            self._fail(
                "Generative video synthesis is not yet available",
                "Switch to Edit My Footage to create a video from your own clips.",
                status="blocked_capability",
            )
            return
        if not any(asset["has_video"] for asset in assets):
            self._fail(
                "Audio-only inputs cannot form a video sequence" if assets else "Add a video or image",
                "Upload at least one visual asset to create a video.",
            )
            return
        if len(assets) > MAX_ASSETS or sum(a["asset_kind"] == "audio" for a in assets) > 1:
            self._fail("Too many assets", f"Use up to {MAX_ASSETS} assets, including one audio-only track.")
            return

        epoch = self._epoch
        params = {
            "project_id": project_id, "intent": intent, "request_id": secrets.token_hex(16),
            "asset_ids": [a["asset_id"] for a in reversed(assets)],
        }
        if approved_external_review:
            params["approved_external_review"] = True
        self._run.update(status="running", headline="Submitting production")
        self._emit()

        def accepted(res: dict) -> None:
            if self._epoch != epoch:
                return
            self._run["active_job_id"] = res["job"]["job_id"]
            self._bridge.call_async("project_save_brief", {"project_id": project_id, "intent": intent}, lambda _: None)
            self.project_data_dirty.emit(project_id)
            if self._cancel_pending:
                self._cancel_pending = False
                self.cancel_production()
            self._poll_timer.start()
            self._poll()

        def submit(retry: bool) -> None:
            def failed(code: str, message: str) -> None:
                if self._epoch != epoch:
                    return
                if retry and code in TRANSIENT:
                    submit(False)
                else:
                    self._fail("Production could not start", message)
            self._bridge.call_async("production_submit", params, accepted, failed)

        submit(True)

    def _poll(self) -> None:
        job_id = self._run["active_job_id"]
        if self._checking or job_id is None:
            return
        epoch = self._epoch
        self._checking = True

        def received(status: dict) -> None:
            if self._epoch == epoch:
                self._checking = False
                self._apply_status(status)

        def failed(code: str, message: str) -> None:
            if self._epoch != epoch:
                return
            self._checking = False
            if code in TRANSIENT:
                self._run["headline"] = "Reconnecting to the worker"
                self._emit()
            else:
                self._fail("Production status is unavailable", message)

        self._bridge.call_async(
            "production_get", {"project_id": self._project_id, "job_id": job_id}, received, failed,
        )

    def _apply_status(self, run: dict) -> None:
        job = run["job"]
        status = job["status"]
        self._run.update(
            active_job_id=job["job_id"], progress=round(run["progress"] * 100),
            aspect_ratio=run["aspect_ratio"], preview_only=run["mode"] == "preview",
        )
        if status == "succeeded":
            self._load_delivery(job["result"])
            return
        if status in ("failed", "cancelled", "interrupted"):
            label = "Production cancelled" if status == "cancelled" else "Production needs attention"
            self._fail(label, job["error_message"], status="cancelled" if status == "cancelled" else "failed")
            return

        key, headline = PHASES.get(run["stage"], ("media", "Waiting for production"))
        if run.get("stage_detail"):
            headline = str(run["stage_detail"])
        if status == "cancellation_requested":
            headline = "Cancelling production"
        elif status == "blocked" and job["error_message"]:
            headline = job["error_message"]
        self._run.update(
            status="running", current_stage_key=key, headline=headline,
            stages=self._stages(key, "running", preview_only=self._run["preview_only"]),
        )
        self._emit()
        if not self._poll_timer.isActive():
            self._poll_timer.start()

    def _load_delivery(self, result: dict) -> None:
        epoch = self._epoch
        project_id = self._project_id
        self._checking = True

        def ready(res: dict) -> None:
            if self._epoch != epoch:
                return
            self._checking = False
            self._poll_timer.stop()
            acceptance = result.get("acceptance", {})
            mode = {
                "degraded_local": "Local editing mode",
                "provided_program": "Supplied composition program",
                "ai_driven": "AI-driven production",
            }.get(acceptance.get("intelligence"))
            decisions = [mode] if mode else []
            creative_eval = result.get("creative_evaluation", {})
            if acceptance.get("creative") == "pending":
                decisions.append("Creative review pending")
            elif acceptance.get("creative") == "passed":
                score = creative_eval.get("overall_score")
                decisions.append(
                    f"Creative evaluation passed ({score}/100)" if isinstance(score, int) else "Creative evaluation passed"
                )
            if acceptance.get("operator_acceptance") == "pending_operator_review" and acceptance.get("creative") != "pending":
                decisions.append("Pending operator creative acceptance")
            if acceptance.get("intelligence") == "ai_driven" and isinstance(result.get("production_plan"), dict):
                niche = result["production_plan"].get("niche")
                if niche:
                    decisions.append(f"Niche: {niche}")
            cdir = creative_eval.get("creative_direction") or {}
            if cdir.get("art_style"):
                decisions.append(f"Style: {cdir['art_style']}")
            engines = creative_eval.get("engines_executed") or []
            if engines:
                decisions.append(f"Engines ({len(engines)}): {', '.join(engines[:6])}")
            self._run.update(
                status="succeeded", headline="Your finished video is ready", progress=100,
                decisions=decisions,
                current_stage_key="delivery",
                stages=self._stages("delivery", "succeeded", preview_only=self._run["preview_only"]),
                timeline_id=result["timeline_id"], timeline_revision=result["timeline_revision"],
                artifact={**result, **res["artifact"]}, artifact_path=res["path"],
            )
            self._emit()
            self.project_data_dirty.emit(project_id)

        def failed(_code: str, message: str) -> None:
            if self._epoch == epoch:
                self._checking = False
                self._fail("Video rendered, but its preview is unavailable", message)

        self._bridge.call_async(
            "artifact_preview_path", {"project_id": project_id, "artifact_id": result["artifact_id"]},
            ready, failed,
        )

    def _fail(self, headline: str, message: str | None, *, status: str = "failed") -> None:
        self._poll_timer.stop()
        self._run.update(
            status=status, headline=headline, error_message=message,
            stages=self._stages(
                self._run["current_stage_key"], "cancelled" if status == "cancelled" else "failed",
                preview_only=self._run["preview_only"],
            ),
        )
        self._emit()

    def cancel_production(self) -> None:
        if self._run["status"] != "running":
            return
        self._run["headline"] = "Cancelling production"
        self._emit()
        job_id = self._run["active_job_id"]
        if job_id is None:
            self._cancel_pending = True
            return
        self._bridge.call_async(
            "job_cancel", {"project_id": self._project_id, "job_id": job_id},
            lambda _: self._poll(), lambda _code, _message: self._poll(),
        )
