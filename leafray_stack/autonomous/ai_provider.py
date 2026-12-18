"""Strict Zero-Cost AI Provider Hub for LeafRay (Antigravity Preferred + Gemini 3.8 Flash Only).

Strict Provider Policy (Assignment 02):
- Antigravity (``agy.exe``, included Gemini 4 Hydrogen quota) is the preferred
  intelligence provider and invokes with clean subprocess environment + MCP load
  budget (``--print-timeout 110s``, ``stdin=DEVNULL``).
- Exclusively **Gemini 3.8 Flash** (``gemini-3.8-flash``) is permitted for Gemini
  tasks. Automatic fallback or demotion to 3.7, 3.6, 3.5, 2.5, or Flash Lite is
  strictly prohibited and removed.
- Transient HTTP 503/429 responses on ``gemini-3.8-flash`` use bounded retries
  and escalate eligible tasks to Antigravity when available.
- Offline deterministic fallbacks are explicitly flagged as unavailable AI and
  never disguised as AI creative reasoning.
- Credentials read strictly in memory from Windows Generic Credential
  ``LeafRay/GeminiFree``; never logged, printed, or persisted.
"""

from __future__ import annotations

import base64
import ctypes as ct
from ctypes import wintypes as w
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
GEMINI_CREDENTIAL_TARGET = "LeafRay/GeminiFree"
GEMINI_CREDENTIAL_TARGETS = (GEMINI_CREDENTIAL_TARGET, "LeafRay/GeminiFree2")
GEMINI_PERMITTED_MODEL = "gemini-3.8-flash"

AGY_EXE_DEFAULT = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
AGY_MODEL_DEFAULT = "gemini-4-hydrogen-low"
AGY_MODELS_BY_EFFORT: dict[str, str] = {
    "low": "gemini-4-hydrogen-low",
    "medium": "gemini-4-hydrogen-medium",
    "high": "gemini-4-hydrogen-high",
    "xhigh": "gemini-4-hydrogen-xhigh",
}
GEMINI_THINKING_LEVELS: dict[str, str] = {
    "low": "low",
    "medium": "medium",
    "high": "high",
    "xhigh": "high",
}
AGY_PINNED_SHA256 = "6d37dca0411c925695687eadc38aa414693fa4ac6f8d91db82b768c2dd600b02"
AGY_PINNED_SHA256S = frozenset({
    AGY_PINNED_SHA256,
    "d9ed57ca40f41b2df6b063c47691c0bad0957f95b1cd8c633be6e463e90f6cd4",
    # Antigravity CLI v1.5.29 (Authenticode Valid: Google LLC)
    "1e6bc614f11310a6c6e9c6d643d3309f071d7d9f099e7e24c9007f0fea59e88c",
})


def _normalize_effort(effort: str | None) -> str:
    val = str(effort or "medium").strip().lower()
    if val in ("low", "medium", "high", "xhigh"):
        return val
    return "medium"


class _CREDENTIAL(ct.Structure):
    _fields_ = [
        ("Flags", w.DWORD),
        ("Type", w.DWORD),
        ("TargetName", w.LPWSTR),
        ("Comment", w.LPWSTR),
        ("LastWritten", w.FILETIME),
        ("CredentialBlobSize", w.DWORD),
        ("CredentialBlob", ct.POINTER(ct.c_ubyte)),
        ("Persist", w.DWORD),
        ("AttributeCount", w.DWORD),
        ("Attributes", ct.c_void_p),
        ("TargetAlias", w.LPWSTR),
        ("UserName", w.LPWSTR),
    ]


def read_gemini_credential(target: str = GEMINI_CREDENTIAL_TARGET) -> str | None:
    """Read Windows Generic Credential strictly in memory; returns None if absent/invalid."""
    if os.name != "nt":
        return None
    try:
        advapi32 = ct.WinDLL("advapi32", use_last_error=True)
        advapi32.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ct.POINTER(ct.POINTER(_CREDENTIAL))]
        advapi32.CredReadW.restype = w.BOOL
        advapi32.CredFree.argtypes = [ct.c_void_p]
        advapi32.CredFree.restype = None

        pcred = ct.POINTER(_CREDENTIAL)()
        if not advapi32.CredReadW(target, 1, 0, ct.byref(pcred)):
            return None
        try:
            raw = bytes(pcred.contents.CredentialBlob[: pcred.contents.CredentialBlobSize])
            key = raw.decode("utf-16-le").rstrip("\x00").strip()
            if not (8 <= len(key) <= 160 and key.isascii()):
                return None
            if not all(ch.isalnum() or ch in ".-_" for ch in key):
                return None
            return key
        finally:
            advapi32.CredFree(pcred)
    except Exception:
        return None


def _clean_agy_env() -> dict[str, str]:
    """Strip inherited nested agent session variables so headless agy.exe boots cleanly."""
    from leafray_stack.runtime_paths import runtime_tmp_dir

    tmp = str(runtime_tmp_dir())
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("ANTIGRAVITY_") and k != "AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP"
    }
    env.setdefault("TEMP", tmp)
    env.setdefault("TMP", tmp)
    if Path(env["TEMP"]).drive.upper() == "C:":
        env["TEMP"] = tmp
    if Path(env["TMP"]).drive.upper() == "C:":
        env["TMP"] = tmp
    env["TMPDIR"] = env["TEMP"]
    return env


@dataclass(frozen=True)
class AIProviderConfig:
    gemini_model: str = GEMINI_PERMITTED_MODEL
    gemini_credential_target: str = GEMINI_CREDENTIAL_TARGET
    billing_disabled_confirmed: bool = False
    wall_budget_seconds: int = 440
    prefer_antigravity_for_complex: bool = True
    agy_timeout_seconds: int = 180
    gemini_timeout_seconds: int = 45
    gemini_max_retries: int = 1
    max_requests_per_run: int = 14
    allow_agy_subprocess: bool = True
    allow_gemini_api: bool = True
    allow_multimodal_attachments: bool = True
    enable_gemini_audio: bool = True
    enable_gemini_video: bool = True
    agy_quota_preserve_threshold: float = 0.08
    allow_local_qwen: bool = False

    def __post_init__(self) -> None:
        if self.gemini_credential_target not in GEMINI_CREDENTIAL_TARGETS:
            raise ValueError("Unsupported Gemini credential target")
        if not 1 <= self.wall_budget_seconds <= 900 or not 1 <= self.max_requests_per_run <= 24:
            raise ValueError("Invalid inference budget")
        if self.gemini_model != GEMINI_PERMITTED_MODEL:
            raise ValueError(f"Only {GEMINI_PERMITTED_MODEL!r} is permitted for Gemini tasks.")


@dataclass
class AIProviderResult:
    ok: bool
    provider: str  # "antigravity" | "gemini_3_8_flash" | "local_qwen_4b" | "ai_unavailable"
    model: str
    task_kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""
    latency_ms: int = 0
    error_detail: str = ""
    is_real_ai: bool = False
    effort: str = "medium"
    multimodal_kinds: list[str] = field(default_factory=list)
    telemetry: dict[str, Any] = field(default_factory=dict)


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


class AIProviderHub:
    """Routes cognitive tasks between Antigravity (preferred) and Gemini 3.8 Flash only."""

    def __init__(self, config: AIProviderConfig | None = None):
        self.config = config or AIProviderConfig()
        self._requests_used = 0
        self._deadline = time.monotonic() + self.config.wall_budget_seconds
        self._gemini_disabled_reason: str | None = None
        self._gemini_timeouts: int = 0
        self._gemini_503s: int = 0
        self._agy_probe_cache: dict[str, Any] | None = None
        self._agy_conversation_id: str | None = None
        self._agy_disabled_reason: str | None = None
        self.event_log: list[dict[str, Any]] = []

    @property
    def requests_remaining(self) -> int:
        return max(0, self.config.max_requests_per_run - self._requests_used)

    def _remaining_seconds(self) -> float:
        return max(0.0, self._deadline - time.monotonic())

    def probe_capabilities(self) -> dict[str, Any]:
        """Return safe non-secret diagnostic summary of permitted providers."""
        targets_present = {tgt: (read_gemini_credential(tgt) is not None) for tgt in GEMINI_CREDENTIAL_TARGETS}
        key_selected = targets_present.get(self.config.gemini_credential_target, False)
        agy_ok = False
        agy_detail = "not_found"
        if AGY_EXE_DEFAULT.is_file():
            sha = hashlib.sha256(AGY_EXE_DEFAULT.read_bytes()).hexdigest().lower()
            agy_detail = "sha_verified" if sha in AGY_PINNED_SHA256S else "sha_mismatch"
            if sha in AGY_PINNED_SHA256S:
                quota = self._probe_agy_usage()
                agy_ok = bool(quota.get("has_quota"))
                if quota.get("detail"):
                    agy_detail = quota["detail"]
        return {
            "gemini_credential_configured": key_selected,
            "gemini_credential_target": self.config.gemini_credential_target,
            "gemini_targets_present": targets_present,
            "billing_disabled_confirmed": self.config.billing_disabled_confirmed,
            "multimodal_authorized": self.config.allow_multimodal_attachments,
            "gemini_permitted_model": GEMINI_PERMITTED_MODEL,
            "gemini_fallback_models_prohibited": True,
            "antigravity_cli_present": AGY_EXE_DEFAULT.is_file(),
            "antigravity_preferred": self.config.prefer_antigravity_for_complex,
            "antigravity_quota_ready": agy_ok,
            "antigravity_status": agy_detail,
            "zero_cost_only": True,
        }

    def _probe_agy_usage(self) -> dict[str, Any]:
        if self._agy_probe_cache is not None:
            return self._agy_probe_cache
        if not AGY_EXE_DEFAULT.is_file():
            self._agy_probe_cache = {"has_quota": False, "detail": "missing_binary"}
            return self._agy_probe_cache
        try:
            proc = subprocess.run(
                [str(AGY_EXE_DEFAULT), "usage", "--json"],
                env=_clean_agy_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=22,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                self._agy_probe_cache = {"has_quota": False, "detail": f"usage_rc_{proc.returncode}"}
                return self._agy_probe_cache
            data = json.loads(proc.stdout)
            groups = (data.get("command") or {}).get("data", {}).get("groups", [])
            has_q = False
            min_frac: float | None = None
            for grp in groups:
                for b in grp.get("buckets", []):
                    frac = b.get("remaining_fraction")
                    if isinstance(frac, (int, float)):
                        fval = float(frac)
                        min_frac = fval if min_frac is None else min(min_frac, fval)
                        if fval > 0.02:
                            has_q = True
            self._agy_probe_cache = {
                "has_quota": has_q,
                "min_remaining_fraction": min_frac if min_frac is not None else 0.0,
                "detail": "quota_available" if has_q else "quota_exhausted",
            }
        except Exception as exc:
            self._agy_probe_cache = {"has_quota": False, "min_remaining_fraction": 0.0, "detail": f"probe_err:{type(exc).__name__}"}
        return self._agy_probe_cache

    def _select_agy_model_and_effort(self, effort: str, quota_info: dict[str, Any]) -> tuple[str, str]:
        eff = _normalize_effort(effort)
        min_frac = float(quota_info.get("min_remaining_fraction") or 0.0)
        if 0.0 < min_frac < float(self.config.agy_quota_preserve_threshold):
            model = "gemini-4-hydrogen-medium" if eff in ("high", "xhigh") else AGY_MODEL_DEFAULT
            cli_effort = "high" if eff in ("high", "xhigh") else eff
            return model, cli_effort
        return AGY_MODELS_BY_EFFORT.get(eff, AGY_MODEL_DEFAULT), eff

    def _record_event(self, res: AIProviderResult) -> AIProviderResult:
        entry: dict[str, Any] = {
            "task_kind": res.task_kind,
            "ok": res.ok,
            "is_real_ai": res.is_real_ai,
            "provider": res.provider,
            "model": res.model,
            "effort": res.effort,
            "multimodal_kinds": list(res.multimodal_kinds),
            "latency_ms": res.latency_ms,
            "error_detail": res.error_detail[:180],
        }
        if res.telemetry:
            entry["telemetry"] = dict(res.telemetry)
        self.event_log.append(entry)
        return res

    def _call_local_qwen(
        self,
        *,
        task_kind: str,
        prompt: str,
        schema: dict[str, Any],
        image_paths: list[Path] | None = None,
        effort: str = "medium",
        max_output_tokens: int = 1024,
    ) -> AIProviderResult:
        t0 = time.monotonic()
        eff = _normalize_effort(effort)
        if not self.config.allow_local_qwen:
            return AIProviderResult(
                ok=False, provider="ai_unavailable", model="Qwen3.5-4B-Q4_K-U.gguf",
                task_kind=task_kind, error_detail="Local Qwen 4B disabled in hub config.",
                effort=eff,
            )
        if self._requests_used >= self.config.max_requests_per_run or self._remaining_seconds() < 12.0:
            return AIProviderResult(
                ok=False, provider="ai_unavailable", model="Qwen3.5-4B-Q4_K-U.gguf",
                task_kind=task_kind, error_detail="Local Qwen 4B request/wall budget exhausted.",
                effort=eff,
            )
        self._requests_used += 1
        img_bytes: list[bytes] = []
        if image_paths:
            for p in image_paths[:4]:
                path = Path(p)
                if path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and path.stat().st_size <= 8 * 1024 * 1024:
                    img_bytes.append(path.read_bytes())
        timeout_s = max(35, min(int(self._remaining_seconds()) - 5, 180))
        try:
            from .local_inference import run_qwen_text_json, run_qwen_vision_json
            if img_bytes:
                parsed, stats = run_qwen_vision_json(
                    img_bytes,
                    prompt,
                    schema,
                    max_tokens=max(128, min(int(max_output_tokens), 512)),
                    context=4096,
                    image_max_tokens=384,
                    timeout=timeout_s,
                )
            else:
                parsed, stats = run_qwen_text_json(
                    prompt,
                    schema,
                    max_tokens=max(128, min(int(max_output_tokens), 640)),
                    context=4096,
                    timeout=timeout_s,
                )
            return AIProviderResult(
                ok=True,
                provider="local_qwen_4b",
                model=str(stats.get("model") or "Qwen3.5-4B-Q4_K-U.gguf"),
                task_kind=task_kind,
                payload=parsed,
                raw_text=json.dumps(parsed),
                latency_ms=int((time.monotonic() - t0) * 1000),
                is_real_ai=True,
                effort=eff,
                multimodal_kinds=["image"] if img_bytes else [],
                telemetry=stats,
            )
        except Exception as exc:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model="Qwen3.5-4B-Q4_K-U.gguf",
                task_kind=task_kind,
                latency_ms=int((time.monotonic() - t0) * 1000),
                error_detail=f"local_qwen_failed:{type(exc).__name__}:{exc}",
                is_real_ai=False,
                effort=eff,
            )

    @staticmethod
    def _mime_for_media(path: Path) -> str | None:
        suf = path.suffix.lower()
        return {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".wav": "audio/wav",
            ".mp3": "audio/mpeg",
            ".flac": "audio/flac",
            ".ogg": "audio/ogg",
            ".mp4": "video/mp4",
            ".mov": "video/quicktime",
        }.get(suf)

    def _call_gemini_38_flash(
        self,
        *,
        task_kind: str,
        prompt: str,
        image_paths: list[Path] | None = None,
        audio_paths: list[Path] | None = None,
        video_paths: list[Path] | None = None,
        response_schema: dict[str, Any] | None = None,
        effort: str = "medium",
        multimodal_authorized: bool = True,
        max_output_tokens: int = 3072,
        temperature: float = 0.25,
    ) -> AIProviderResult:
        t0 = time.monotonic()
        eff = _normalize_effort(effort)
        if not self.config.allow_gemini_api:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=GEMINI_PERMITTED_MODEL,
                task_kind=task_kind,
                effort=eff,
                error_detail="Gemini API disabled cleanly in offline mode.",
            )
        if (image_paths or audio_paths or video_paths) and (
            not multimodal_authorized or not self.config.allow_multimodal_attachments
        ):
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=GEMINI_PERMITTED_MODEL,
                task_kind=task_kind,
                effort=eff,
                error_detail="Multimodal media transfer blocked by authorization policy.",
            )
        if self._gemini_disabled_reason:
            return AIProviderResult(False, "ai_unavailable", GEMINI_PERMITTED_MODEL, task_kind,
                                    error_detail=self._gemini_disabled_reason, effort=eff)
        if self.requests_remaining <= 0 or self._remaining_seconds() < 1:
            return AIProviderResult(False, "ai_unavailable", GEMINI_PERMITTED_MODEL, task_kind,
                                    error_detail="Per-run inference budget reached.", effort=eff)
        key = read_gemini_credential(self.config.gemini_credential_target)
        if not key:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=GEMINI_PERMITTED_MODEL,
                task_kind=task_kind,
                effort=eff,
                error_detail="Selected Gemini Windows Generic Credential missing.",
            )

        base_parts: list[dict[str, Any]] = [{"text": prompt}]
        av_parts: list[dict[str, Any]] = []
        mm_kinds: list[str] = []
        for img_path in (image_paths or [])[:8]:
            ip = Path(img_path)
            mime = self._mime_for_media(ip)
            if ip.is_file() and mime and mime.startswith("image/") and ip.stat().st_size <= 1_800_000:
                base_parts.append(
                    {
                        "inlineData": {
                            "mimeType": mime,
                            "data": base64.b64encode(ip.read_bytes()).decode("ascii"),
                        }
                    }
                )
                if "image" not in mm_kinds:
                    mm_kinds.append("image")

        if self.config.enable_gemini_audio:
            for aud_path in (audio_paths or [])[:2]:
                ap = Path(aud_path)
                mime = self._mime_for_media(ap)
                if ap.is_file() and mime and mime.startswith("audio/") and ap.stat().st_size <= 3_500_000:
                    av_parts.append(
                        {
                            "inlineData": {
                                "mimeType": mime,
                                "data": base64.b64encode(ap.read_bytes()).decode("ascii"),
                            }
                        }
                    )
                    if "audio" not in mm_kinds:
                        mm_kinds.append("audio")

        if self.config.enable_gemini_video:
            for vid_path in (video_paths or [])[:1]:
                vp = Path(vid_path)
                mime = self._mime_for_media(vp)
                if vp.is_file() and mime and mime.startswith("video/") and vp.stat().st_size <= 5_500_000:
                    av_parts.append(
                        {
                            "inlineData": {
                                "mimeType": mime,
                                "data": base64.b64encode(vp.read_bytes()).decode("ascii"),
                            }
                        }
                    )
                    if "video" not in mm_kinds:
                        mm_kinds.append("video")

        active_parts = list(base_parts) + list(av_parts)
        thinking_level = GEMINI_THINKING_LEVELS.get(eff, "medium")
        gen_cfg: dict[str, Any] = {
            "maxOutputTokens": max_output_tokens,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingLevel": thinking_level},
        }
        if response_schema is not None:
            gen_cfg["responseJsonSchema"] = response_schema

        req_timeout = max(8, int(self.config.gemini_timeout_seconds))
        if eff in ("high", "xhigh") and req_timeout < 45:
            req_timeout = 45

        url = f"{GEMINI_API_BASE}/{GEMINI_PERMITTED_MODEL}:generateContent"
        last_err = ""
        dropped_av = False
        for attempt in range(self.config.gemini_max_retries + 1):
            remaining = self._remaining_seconds()
            if self.requests_remaining <= 0 or remaining < 1:
                break
            body = json.dumps({"contents": [{"parts": active_parts}], "generationConfig": gen_cfg}).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
            )
            try:
                self._requests_used += 1
                with urllib.request.urlopen(req, timeout=min(req_timeout, remaining)) as resp:
                    raw_json = json.loads(resp.read(512 * 1024 + 1).decode("utf-8"))
                cands = raw_json.get("candidates") or []
                text_out = ""
                if cands:
                    text_out = "".join(
                        p.get("text", "")
                        for p in (cands[0].get("content") or {}).get("parts", [])
                        if not p.get("thought")
                    )
                cleaned = _strip_json_fences(text_out)
                parsed = json.loads(cleaned)
                if not isinstance(parsed, dict):
                    raise ValueError("Expected top-level JSON object")
                used_kinds = list(mm_kinds) if not dropped_av else [k for k in mm_kinds if k == "image"]
                return AIProviderResult(
                    ok=True,
                    provider="gemini_3_8_flash",
                    model=GEMINI_PERMITTED_MODEL,
                    task_kind=task_kind,
                    payload=parsed,
                    raw_text=cleaned[:2000],
                    latency_ms=round((time.monotonic() - t0) * 1000),
                    is_real_ai=True,
                    effort=eff,
                    multimodal_kinds=used_kinds,
                )
            except urllib.error.HTTPError as exc:
                last_err = f"{GEMINI_PERMITTED_MODEL} HTTP {exc.code}"
                if exc.code in (401, 403, 429):
                    self._gemini_disabled_reason = last_err
                    break
                if exc.code == 400 and "responseJsonSchema" in gen_cfg:
                    gen_cfg.pop("responseJsonSchema", None)
                    continue
                if exc.code == 400 and av_parts and not dropped_av:
                    active_parts = list(base_parts)
                    dropped_av = True
                    continue
                if exc.code == 503:
                    self._gemini_503s += 1
                    if self._gemini_503s >= 2:
                        self._gemini_disabled_reason = last_err
                        break
                if exc.code in (500, 502, 503, 504) and attempt < self.config.gemini_max_retries and self._remaining_seconds() > 3:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
            except Exception as exc:
                last_err = f"{GEMINI_PERMITTED_MODEL} {type(exc).__name__}"
                if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
                    self._gemini_timeouts += 1
                    if self._gemini_timeouts >= 2 or not self.config.gemini_max_retries:
                        self._gemini_disabled_reason = last_err
                        break
                if av_parts and not dropped_av and self._remaining_seconds() > 35:
                    # Audio/video inline bytes can occasionally stall; degrade to filmstrips + text audio summary on retry
                    active_parts = list(base_parts)
                    dropped_av = True
                    continue
                if attempt < self.config.gemini_max_retries and self._remaining_seconds() > 25:
                    time.sleep(1.0)
                    continue
                break

        return AIProviderResult(
            ok=False,
            provider="ai_unavailable",
            model=GEMINI_PERMITTED_MODEL,
            task_kind=task_kind,
            latency_ms=round((time.monotonic() - t0) * 1000),
            error_detail=last_err or f"{GEMINI_PERMITTED_MODEL} unavailable.",
            effort=eff,
            multimodal_kinds=mm_kinds,
        )

    def _call_antigravity_cli(
        self,
        *,
        task_kind: str,
        prompt: str,
        schema: dict[str, Any],
        image_paths: list[Path] | None = None,
        audio_paths: list[Path] | None = None,
        video_paths: list[Path] | None = None,
        effort: str = "medium",
        multimodal_authorized: bool = True,
    ) -> AIProviderResult | None:
        eff = _normalize_effort(effort)
        if (not self.config.allow_agy_subprocess or self._agy_disabled_reason
                or self.requests_remaining <= 0 or self._remaining_seconds() < 45):
            return None
        if (image_paths or audio_paths or video_paths) and (
            not multimodal_authorized or not self.config.allow_multimodal_attachments
        ):
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=AGY_MODEL_DEFAULT,
                task_kind=task_kind,
                effort=eff,
                error_detail="Multimodal media transfer blocked by authorization policy.",
            )
        if not AGY_EXE_DEFAULT.is_file():
            self._agy_disabled_reason = "missing_binary"
            return None
        sha = hashlib.sha256(AGY_EXE_DEFAULT.read_bytes()).hexdigest().lower()
        if sha not in AGY_PINNED_SHA256S:
            self._agy_disabled_reason = "sha_mismatch"
            return None
        quota = self._probe_agy_usage()
        if not quota.get("has_quota"):
            self._agy_disabled_reason = quota.get("detail", "no_quota")
            return None

        selected_model, selected_effort = self._select_agy_model_and_effort(eff, quota)
        t0 = time.monotonic()
        try:
            from leafray_stack.runtime_paths import runtime_tmp_dir

            with tempfile.TemporaryDirectory(prefix="leafray-agy-", dir=str(runtime_tmp_dir())) as td:
                work = Path(td).resolve()
                frames_dir = (work / "frames").resolve()
                staged_media: list[tuple[str, int, Path]] = []
                mm_kinds: list[str] = []

                for idx, src in enumerate((image_paths or [])[:8]):
                    src_p = Path(src)
                    if src_p.is_file() and src_p.stat().st_size <= 2_500_000:
                        frames_dir.mkdir(parents=True, exist_ok=True)
                        ext = ".png" if src_p.suffix.lower() == ".png" else ".jpg"
                        dst = frames_dir / f"frame_{idx:02d}{ext}"
                        shutil.copy2(src_p, dst)
                        staged_media.append(("image", idx, dst))
                        if "image" not in mm_kinds:
                            mm_kinds.append("image")

                # Headless agy CLI inspects visual contact sheets & waveform PNGs reliably via read_file;
                # only stage raw audio/video binaries if no images were supplied (avoids CLI binary-read stalls).
                if not image_paths:
                    for idx, src in enumerate((audio_paths or [])[:2]):
                        src_p = Path(src)
                        mime = self._mime_for_media(src_p)
                        if src_p.is_file() and mime and mime.startswith("audio/") and src_p.stat().st_size <= 3_500_000:
                            frames_dir.mkdir(parents=True, exist_ok=True)
                            dst = frames_dir / f"audio_{idx:02d}{src_p.suffix.lower()}"
                            shutil.copy2(src_p, dst)
                            staged_media.append(("audio", idx, dst))
                            if "audio" not in mm_kinds:
                                mm_kinds.append("audio")

                    for idx, src in enumerate((video_paths or [])[:1]):
                        src_p = Path(src)
                        mime = self._mime_for_media(src_p)
                        if src_p.is_file() and mime and mime.startswith("video/") and src_p.stat().st_size <= 5_500_000:
                            frames_dir.mkdir(parents=True, exist_ok=True)
                            dst = frames_dir / f"video_{idx:02d}{src_p.suffix.lower()}"
                            shutil.copy2(src_p, dst)
                            staged_media.append(("video", idx, dst))
                            if "video" not in mm_kinds:
                                mm_kinds.append("video")

                deny_rules = [
                    "write_file(*)",
                    "edit_file(*)",
                    "read_url(*)",
                    "execute_url(*)",
                    "command(*)",
                    "unsandboxed(*)",
                    "mcp(*)",
                ]
                perms: dict[str, Any] = {"deny": deny_rules}
                trusted = [str(work)]
                effective_prompt = prompt
                if staged_media:
                    perms["allow"] = [f"read_file({frames_dir.as_posix()}/*)"]
                    trusted.append(str(frames_dir))
                    file_lines = "\n".join(
                        f"- {kind}[{idx}]: {dst.as_posix()}" for kind, idx, dst in staged_media
                    )
                    effective_prompt = (
                        "First inspect ONLY these attached media files using read_file before producing your JSON response:\n"
                        f"{file_lines}\n\n"
                        f"{prompt}"
                    )
                else:
                    deny_rules.insert(0, "read_file(*)")

                schema_json = json.dumps(schema)
                schema_arg: str
                if len(schema_json) > 3500:
                    schema_path = work / "response_schema.json"
                    schema_path.write_text(schema_json, encoding="utf-8")
                    schema_arg = str(schema_path)
                else:
                    schema_arg = schema_json

                sp = work / "settings.json"
                settings_payload: dict[str, Any] = {
                    "agentMode": "",
                    "useG1Credits": False,
                    "modelProvider": "",
                    "allowNonWorkspaceAccess": False,
                    "historySize": 0,
                    "trustedWorkspaces": trusted,
                    "permissions": perms,
                }
                if not staged_media:
                    settings_payload["toolPermission"] = "strict"
                sp.write_text(
                    json.dumps(settings_payload),
                    encoding="utf-8",
                )
                timeout_s = min(int(self.config.agy_timeout_seconds), int(self._remaining_seconds()) - 5)
                if timeout_s < 30:
                    return None
                cmd = [
                    str(AGY_EXE_DEFAULT),
                    "--settings",
                    str(sp),
                ]
                if staged_media:
                    cmd.extend(["--add-dir", str(frames_dir)])
                cmd.extend(
                    [
                        "--disable-slash-commands",
                        "--model",
                        selected_model,
                        "--effort",
                        selected_effort,
                        "--print-timeout",
                        f"{timeout_s}s",
                        "--output-format",
                        "json",
                        "--json-schema",
                        schema_arg,
                        "--log-file",
                        str(work / "agy_runtime.log"),
                        "--print",
                        effective_prompt,
                    ]
                )
                self._requests_used += 1
                proc = subprocess.run(
                    cmd,
                    cwd=td,
                    env=_clean_agy_env(),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s + 5,
                )
                if proc.returncode != 0 or not proc.stdout.strip():
                    return AIProviderResult(
                        ok=False,
                        provider="ai_unavailable",
                        model=selected_model,
                        task_kind=task_kind,
                        latency_ms=round((time.monotonic() - t0) * 1000),
                        error_detail=f"agy rc={proc.returncode}",
                        effort=eff,
                        multimodal_kinds=mm_kinds,
                    )
                outer = json.loads(proc.stdout)
                if outer.get("conversation_id"):
                    self._agy_conversation_id = str(outer["conversation_id"])
                parsed = outer.get("structured_output")
                if not isinstance(parsed, dict):
                    raw = outer.get("response")
                    if isinstance(raw, str):
                        try:
                            whole = json.loads(_strip_json_fences(raw))
                            if isinstance(whole, dict):
                                parsed = whole
                        except Exception:
                            parsed = None
                        if not isinstance(parsed, dict):
                            for line in reversed([l.strip() for l in raw.splitlines() if l.strip()]):
                                try:
                                    cand = json.loads(_strip_json_fences(line))
                                    if isinstance(cand, dict):
                                        parsed = cand
                                        break
                                except Exception:
                                    continue
                    elif isinstance(raw, dict):
                        parsed = raw
                if not isinstance(parsed, dict):
                    return AIProviderResult(
                        ok=False,
                        provider="ai_unavailable",
                        model=selected_model,
                        task_kind=task_kind,
                        latency_ms=round((time.monotonic() - t0) * 1000),
                        error_detail="agy returned unparseable JSON payload",
                        effort=eff,
                        multimodal_kinds=mm_kinds,
                    )
                return AIProviderResult(
                    ok=True,
                    provider="antigravity",
                    model=selected_model,
                    task_kind=task_kind,
                    payload=parsed,
                    raw_text=json.dumps(parsed)[:2000],
                    latency_ms=round((time.monotonic() - t0) * 1000),
                    is_real_ai=True,
                    effort=eff,
                    multimodal_kinds=mm_kinds,
                )
        except subprocess.TimeoutExpired:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=selected_model,
                task_kind=task_kind,
                latency_ms=round((time.monotonic() - t0) * 1000),
                error_detail=f"agy subprocess exceeded {self.config.agy_timeout_seconds + 15}s",
                effort=eff,
                multimodal_kinds=mm_kinds,
            )
        except Exception as exc:
            self._agy_disabled_reason = f"err:{type(exc).__name__}"
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=selected_model,
                task_kind=task_kind,
                latency_ms=round((time.monotonic() - t0) * 1000),
                error_detail=str(exc)[:180],
                effort=eff,
                multimodal_kinds=mm_kinds,
            )

    def request_structured(
        self,
        *,
        task_kind: str,
        prompt: str,
        schema: dict[str, Any],
        image_paths: list[Path] | None = None,
        audio_paths: list[Path] | None = None,
        video_paths: list[Path] | None = None,
        prefer_antigravity: bool = False,
        effort: str = "medium",
        escalation_effort: str | None = None,
        multimodal_authorized: bool = True,
        max_output_tokens: int = 3072,
        temperature: float = 0.25,
    ) -> AIProviderResult:
        """Route structured task between Antigravity (preferred complex) and Gemini 3.8 Flash only."""
        eff = _normalize_effort(effort)
        esc_eff = _normalize_effort(escalation_effort or effort)
        if self.config.allow_local_qwen:
            qwen_res = self._call_local_qwen(
                task_kind=task_kind,
                prompt=prompt,
                schema=schema,
                image_paths=image_paths,
                effort=eff,
                max_output_tokens=max_output_tokens,
            )
            if qwen_res.ok or (not self.config.allow_gemini_api and not self.config.allow_agy_subprocess):
                return self._record_event(qwen_res)

        if prefer_antigravity and self.config.prefer_antigravity_for_complex:
            agy_res = self._call_antigravity_cli(
                task_kind=task_kind,
                prompt=prompt,
                schema=schema,
                image_paths=image_paths,
                audio_paths=audio_paths,
                video_paths=video_paths,
                effort=eff,
                multimodal_authorized=multimodal_authorized,
            )
            if agy_res is not None and (agy_res.ok or not multimodal_authorized):
                return self._record_event(agy_res)

        gem_res = self._call_gemini_38_flash(
            task_kind=task_kind,
            prompt=prompt,
            image_paths=image_paths,
            audio_paths=audio_paths,
            video_paths=video_paths,
            response_schema=schema,
            effort=eff,
            multimodal_authorized=multimodal_authorized,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )
        if gem_res.ok:
            return self._record_event(gem_res)

        if not prefer_antigravity and self.config.prefer_antigravity_for_complex and multimodal_authorized:
            agy_res = self._call_antigravity_cli(
                task_kind=task_kind,
                prompt=prompt,
                schema=schema,
                image_paths=image_paths,
                audio_paths=audio_paths,
                video_paths=video_paths,
                effort=esc_eff,
                multimodal_authorized=multimodal_authorized,
            )
            if agy_res is not None and agy_res.ok:
                return self._record_event(agy_res)
            if agy_res is not None:
                gem_res.error_detail = f"{gem_res.error_detail} | Escalated Antigravity: {agy_res.error_detail}"

        return self._record_event(gem_res)


def verify_gemini_credential_target(
    target: str,
    *,
    billing_disabled_confirmed: bool = False,
    live_test: bool = False,
    timeout_s: int = 20,
) -> dict[str, Any]:
    """Independently verify one allowlisted Gemini Windows credential without exposing secrets."""
    if target not in GEMINI_CREDENTIAL_TARGETS:
        raise ValueError("Unsupported Gemini credential target")
    key = read_gemini_credential(target)
    report: dict[str, Any] = {
        "target": target,
        "permitted_model": GEMINI_PERMITTED_MODEL,
        "credential_present": key is not None,
        "billing_disabled_confirmed": bool(billing_disabled_confirmed),
        "metadata_ok": False,
        "metadata_status": "not_checked",
        "live_generation_ok": None,
        "live_status": "skipped",
    }
    if not key:
        report["metadata_status"] = "missing_or_invalid_credential"
        return report

    req = urllib.request.Request(
        f"{GEMINI_API_BASE}/{GEMINI_PERMITTED_MODEL}",
        headers={"x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(req, timeout=max(5, int(timeout_s))) as resp:
            meta = json.loads(resp.read(128 * 1024).decode("utf-8"))
        report["metadata_ok"] = meta.get("name") == f"models/{GEMINI_PERMITTED_MODEL}"
        report["metadata_status"] = "ok" if report["metadata_ok"] else "unexpected_model_metadata"
    except urllib.error.HTTPError as exc:
        report["metadata_status"] = f"http_{exc.code}"
    except Exception as exc:
        report["metadata_status"] = f"error:{type(exc).__name__}"

    if live_test:
        if not billing_disabled_confirmed:
            report["live_generation_ok"] = False
            report["live_status"] = "blocked_billing_unconfirmed"
            return report
        hub = AIProviderHub(
            AIProviderConfig(
                gemini_credential_target=target,
                billing_disabled_confirmed=True,
                allow_agy_subprocess=False,
                allow_gemini_api=True,
                allow_multimodal_attachments=False,
                gemini_timeout_seconds=max(10, int(timeout_s)),
                gemini_max_retries=1,
                max_requests_per_run=2,
                wall_budget_seconds=max(15, int(timeout_s) + 10),
            )
        )
        res = hub.request_structured(
            task_kind="verify_gemini_credential_live",
            prompt='Reply ONLY with strict JSON {"ok": true}.',
            schema={"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]},
            effort="low",
            multimodal_authorized=False,
            max_output_tokens=64,
        )
        report["live_generation_ok"] = bool(res.ok and res.payload.get("ok") is True)
        report["live_status"] = "ok" if res.ok else (res.error_detail or "failed")
    return report


def verify_dual_gemini_configurations(
    *,
    confirmed_billing_disabled_targets: tuple[str, ...] = (),
    live_test: bool = False,
    timeout_s: int = 20,
) -> dict[str, Any]:
    """Verify both LeafRay/GeminiFree and LeafRay/GeminiFree2 independently (zero secrets emitted)."""
    confirmed = set(confirmed_billing_disabled_targets)
    results = {
        tgt: verify_gemini_credential_target(
            tgt,
            billing_disabled_confirmed=(tgt in confirmed),
            live_test=live_test,
            timeout_s=timeout_s,
        )
        for tgt in GEMINI_CREDENTIAL_TARGETS
    }
    return {
        "permitted_model": GEMINI_PERMITTED_MODEL,
        "targets": results,
        "all_credentials_present": all(r["credential_present"] for r in results.values()),
        "all_metadata_ok": all(r["metadata_ok"] for r in results.values()),
    }
