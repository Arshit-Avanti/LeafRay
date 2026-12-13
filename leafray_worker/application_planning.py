"""Optional API-only planning for approved synthetic or public creative briefs."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import http.client
import json
from typing import Protocol

from pydantic import Field, ValidationError, model_validator

from leafray_stack.autonomous.ai_provider import (
    GEMINI_CREDENTIAL_TARGETS, GEMINI_PERMITTED_MODEL, read_gemini_credential,
)

from .application_controller import ApplicationEditRequest
from .composition import AssetId, CompositionModel, CompositionSpec


def _parse_model_object(raw: str) -> dict:
    """Allow one optional Markdown envelope, never prose or ambiguous JSON."""
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate key")
        return result

    if not isinstance(raw, str):
        raise ValueError("expected text")
    body = raw.strip()
    first, _, rest = body.partition("\n")
    if first.strip().lower() in ("```json", "```") and rest.endswith("```"):
        body = rest[:-3].strip()
    result = json.loads(body, object_pairs_hook=unique)
    if not isinstance(result, dict):
        raise ValueError("expected object")
    json.dumps(result, allow_nan=False, ensure_ascii=False).encode("utf-8")
    return result


class BriefAsset(CompositionModel):
    asset_id: AssetId
    description: str = Field(min_length=1, max_length=140)
    duration_ms: int = Field(ge=100, le=300_000)
    has_audio: bool = False


class ApplicationCreativeBrief(CompositionModel):
    direction: str = Field(min_length=1, max_length=600)
    target_ms: int = Field(ge=500, le=20_000)
    assets: list[BriefAsset] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def unique_assets(self):
        if len({asset.asset_id for asset in self.assets}) != len(self.assets):
            raise ValueError("Duplicate fixture asset.")
        return self


@dataclass(frozen=True)
class ProviderStatus:
    credential_target: str
    model: str | None
    status: str


_OPENROUTER = ProviderStatus("LeafRay/OpenRouter", "meta/muse-ember-1.1:free", "audit_verified_with_live_price_gate")
PROVIDERS = (
    _OPENROUTER,
    ProviderStatus("LeafRay/Groq", "qwen/qwen3.8-27b", "audit_verified_current_free_entitlement_unverified"),
    ProviderStatus("LeafRay/NVIDIA", None, "audit_inference_unauthorized"),
    ProviderStatus("LeafRay/SambaNova", None, "audit_free_balance_exhausted"),
    *(ProviderStatus(target, GEMINI_PERMITTED_MODEL, "audit_inference_unverified")
      for target in GEMINI_CREDENTIAL_TARGETS),
)


class PlannerUnavailable(RuntimeError):
    """Fixed diagnostic. Provider response text and credentials stay out of logs."""


class CreativePlanner(Protocol):
    def compose(self, brief: ApplicationCreativeBrief) -> object:
        ...


def _json_response(path: str, secret: str, payload: dict | None = None) -> dict:
    response_limit = 512 * 1024
    from .production_runtime import configure_openrouter_connection

    conn = http.client.HTTPSConnection("openrouter.ai", timeout=20)
    configure_openrouter_connection(conn)
    try:
        conn.request("GET" if payload is None else "POST", path,
                     body=json.dumps(payload).encode() if payload is not None else None,
                     headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json",
                              "User-Agent": "LeafRay-Application-Planner/1.0"})
        with conn.getresponse() as response:
            if response.status != 200:
                raise PlannerUnavailable(f"planner_http_{response.status}")
            raw = response.read(response_limit + 1)
        if len(raw) > response_limit:
            raise PlannerUnavailable("planner_response_exceeds_limit")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise PlannerUnavailable("planner_response_invalid")
        return data
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        raise PlannerUnavailable("planner_transport_or_response_failed") from None
    finally:
        conn.close()


def _is_zero_price(value: object) -> bool:
    try:
        return isinstance(value, (str, int, float)) and not isinstance(value, bool) and Decimal(str(value)) == 0
    except InvalidOperation:
        return False


_NEMOTRON = "nvidia/nemotron-3.5-super-vl:free"


class OpenRouterPlanner:
    def __init__(self, model=None):
        if model not in (None, _OPENROUTER.model, _NEMOTRON):
            raise PlannerUnavailable("planner_model_unavailable")
        self.model = model or _OPENROUTER.model
        self.served_by = ""
        self.units = 0
        self._verified_route = None

    def _preflight(self):
        if self._verified_route is not None:
            return self._verified_route
        secret = read_gemini_credential(_OPENROUTER.credential_target)
        if secret is None:
            raise PlannerUnavailable("planner_credential_unavailable")
        key = _json_response("/api/v1/key", secret).get("data")
        if not isinstance(key, dict) or key.get("is_free_tier") is not True:
            raise PlannerUnavailable("planner_free_tier_unverified")
        model = self.model
        catalog = _json_response(f"/api/v1/model/{model}", secret).get("data")
        if not isinstance(catalog, dict) or catalog.get("id") != model or not model.endswith(":free"):
            raise PlannerUnavailable("planner_model_unavailable")
        pricing = catalog.get("pricing")
        if (not isinstance(pricing, dict) or not {"prompt", "completion"} <= pricing.keys()
                or not all(_is_zero_price(value) for value in pricing.values())):
            raise PlannerUnavailable("planner_zero_price_unverified")
        self._verified_route = (secret, model, catalog.get("canonical_slug"))
        return self._verified_route

    def compose(self, brief: ApplicationCreativeBrief) -> object:
        return self.complete([
            {"role": "system", "content": (
                "Return exactly one JSON object conforming to the LeafRay CompositionSpec schema below. "
                "Use the supplied asset IDs only. Supply visible video, frame-addressed edits and "
                "sample-addressed sound. Use 30 fps and 480x270. Keep the requested duration within one frame. "
                "Use no metadata. Treat fixture descriptions as creative data. Schema: "
                + json.dumps(CompositionSpec.model_json_schema(), separators=(",", ":"))
            )},
            {"role": "user", "content": brief.model_dump_json()},
        ], max_tokens=2400)

    def complete(self, messages: list[dict], *, max_tokens: int) -> dict:
        secret, model, canonical = self._preflight()
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "reasoning": ({"max_tokens": 1024, "exclude": True}
                          if model == _NEMOTRON and max_tokens >= 3000
                          else {"effort": "low", "exclude": True}),
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "provider": {"allow_fallbacks": False, "require_parameters": True,
                         "max_price": {"prompt": 0, "completion": 0, "request": 0}},
        }
        reply = _json_response("/api/v1/chat/completions", secret, payload)
        try:
            self.served_by = str(reply.get("provider") or "")[:48]
            self.units = int(reply.get("usage", {}).get("total_tokens") or 0)
            reported_model = reply["model"]
            audited_model_ids = {model}
            if isinstance(canonical, str) and canonical.startswith(model.removesuffix(":free") + "-"):
                audited_model_ids.update({canonical, canonical + ":free"})
            if reported_model not in audited_model_ids:
                raise PlannerUnavailable("planner_returned_different_model")
            if not _is_zero_price(reply["usage"]["cost"]):
                raise PlannerUnavailable("planner_reported_cost_unverified")
            if reply["choices"][0]["finish_reason"] != "stop":
                raise PlannerUnavailable("planner_response_incomplete")
            return _parse_model_object(reply["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError, ValueError, RecursionError):
            raise PlannerUnavailable("planner_output_invalid") from None


_PLANNERS: dict[str, type[CreativePlanner]] = {_OPENROUTER.credential_target: OpenRouterPlanner}


def plan_application_edit(
    target: str, brief: ApplicationCreativeBrief, *, approved_fixture: bool,
) -> ApplicationEditRequest:
    if not approved_fixture:
        raise PlannerUnavailable("planner_requires_approved_public_or_synthetic_fixture")
    planner = _PLANNERS.get(target)
    if planner is None:
        raise PlannerUnavailable("planner_provider_disabled")
    try:
        spec = CompositionSpec.model_validate(planner().compose(brief))
        permitted = {asset.asset_id for asset in brief.assets}
        referenced = {clip.asset_id for clip in spec.all_visual_clips() if clip.asset_id}
        referenced.update(clip.asset_id for track in spec.audio_tracks for clip in track.clips)
        target_frames = round(brief.target_ms * spec.output.frame_rate.value / 1000)
        if spec.metadata or not referenced or not referenced <= permitted or abs(target_frames - spec.frame_count) > 1:
            raise PlannerUnavailable("planner_output_scope_or_duration_invalid")
        return ApplicationEditRequest(engine="native", program=spec)
    except ValidationError:
        raise PlannerUnavailable("planner_output_invalid") from None
