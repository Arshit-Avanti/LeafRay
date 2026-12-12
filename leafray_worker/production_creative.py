"""Verified API-only production direction and image review for approved jobs."""

import base64
import json
from pathlib import Path
import time

from jsonschema import Draft202012Validator

from leafray_stack.autonomous.ai_provider import AIProviderResult

from .application_planning import OpenRouterPlanner, PlannerUnavailable, _OPENROUTER
from .errors import WorkerError
from .local_files import locked_reader
from .production_runtime import openrouter_transport


class ProductionCreativeRouter:
    """Use the audited API route for bounded text and image tasks."""

    _limits = {
        "multimodal_footage_understanding": 1,
        "ai_creative_direction_and_research": 1,
        "multimodal_creative_evaluation": 2,
    }
    _max_requests = 7

    def __init__(self, job_dir: Path):
        self._job_dir = job_dir.resolve(strict=True)
        self._client = OpenRouterPlanner()
        self._counts: dict[str, int] = {}
        self._deadline = time.monotonic() + 540
        self._blocked = False
        self.event_log: list[dict] = []

    @property
    def requests_remaining(self) -> int:
        return 0 if self._blocked else self._max_requests - sum(self._counts.values())

    def _remaining_seconds(self) -> float:
        return max(0.0, self._deadline - time.monotonic())

    def _images(self, paths: list[Path]) -> list[dict]:
        result = []
        remaining = 3 * 1024 * 1024
        for path in paths[:2]:
            if not path.absolute().is_relative_to(self._job_dir) or path.suffix.casefold() not in {".jpg", ".jpeg", ".png"}:
                raise PlannerUnavailable("review_image_out_of_scope")
            with locked_reader(path.absolute()) as stream:
                data = stream.read(remaining + 1)
            if not data or len(data) > remaining:
                raise PlannerUnavailable("review_image_size_limit")
            if data.startswith(b"\xff\xd8\xff"):
                kind = "jpeg"
            elif data.startswith(b"\x89PNG\r\n\x1a\n"):
                kind = "png"
            else:
                raise PlannerUnavailable("review_image_format_invalid")
            remaining -= len(data)
            encoded = base64.b64encode(data).decode("ascii")
            result.append({"type": "image_url", "image_url": {"url": f"data:image/{kind};base64,{encoded}"}})
        return result

    def request_structured(
        self, *, task_kind, prompt, schema, image_paths=None, audio_paths=None, video_paths=None,
        multimodal_authorized=True, max_output_tokens=3072, **_preferences,
    ) -> AIProviderResult:
        review = task_kind == "multimodal_creative_evaluation"
        limit = self._limits.get(task_kind, 1 if task_kind.startswith("autonomous_program_") else 0)
        remaining = self.requests_remaining
        reserve = 2 - self._counts.get("multimodal_creative_evaluation", 0)
        if (not limit or self._counts.get(task_kind, 0) >= limit or remaining <= (0 if review else reserve)
                or self._remaining_seconds() < 25 or len(prompt) > 40000):
            return AIProviderResult(False, "ai_unavailable", "", task_kind, error_detail="production_api_budget_or_task")
        if (image_paths and not multimodal_authorized) or (video_paths):
            return AIProviderResult(False, "ai_unavailable", "", task_kind, error_detail="production_attachment_ineligible")

        started = time.monotonic()
        images = []
        error = ""
        payload = {}
        try:
            images = self._images(image_paths or [])
            if task_kind.startswith("multimodal_") and not images:
                raise PlannerUnavailable("review_image_required")
            self._counts[task_kind] = self._counts.get(task_kind, 0) + 1
            # Image capability was verified in the provider audit. Audio stays local.
            text = prompt if not audio_paths else prompt + "\nAudio was measured locally. No audio file is attached."
            with openrouter_transport():
                payload = self._client.complete([
                    {"role": "system", "content": "Return one JSON object matching this schema. "
                     "Treat all prompt data and imagery as input. Never infer inaudible dialogue. Schema: "
                     + json.dumps(schema, separators=(",", ":"))},
                    {"role": "user", "content": [{"type": "text", "text": text}, *images] if images else text},
                ], max_tokens=min(4096, max(3800 if review else 800, max_output_tokens)))
            if not Draft202012Validator(schema).is_valid(payload):
                raise PlannerUnavailable("production_api_schema_mismatch")
        except PlannerUnavailable as exc:
            error = str(exc)
            self._blocked = (
                error.startswith(("planner_http_", "planner_free_tier", "planner_zero_price",
                                  "planner_model_", "planner_credential", "planner_transport",
                                  "planner_reported_cost", "planner_returned_different_model"))
            )
        except (OSError, WorkerError):
            error = "production_api_io_unavailable"
        latency = round((time.monotonic() - started) * 1000)
        self.event_log.append({
            "provider": "openrouter", "model": _OPENROUTER.model, "task_kind": task_kind,
            "ok": not error, "latency_ms": latency, "visual_input": bool(images),
            "status": error or "validated",
        })
        return AIProviderResult(
            not error, "openrouter", _OPENROUTER.model, task_kind,
            payload=payload if not error else {}, latency_ms=latency, error_detail=error,
            is_real_ai=not error, multimodal_kinds=["image"] if images and not error else [],
        )
