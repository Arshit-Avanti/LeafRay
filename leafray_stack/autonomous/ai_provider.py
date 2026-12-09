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
GEMINI_PERMITTED_MODEL = "gemini-3.8-flash"

AGY_EXE_DEFAULT = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
AGY_MODEL_DEFAULT = "gemini-4-hydrogen-low"
AGY_PINNED_SHA256 = "d9ed57ca40f41b2df6b063c47691c0bad0957f95b1cd8c633be6e463e90f6cd4"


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
    return {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("ANTIGRAVITY_") and k != "AGY_REQUIRE_AUTHENTICATED_UI_BOOTSTRAP"
    }


@dataclass(frozen=True)
class AIProviderConfig:
    gemini_model: str = GEMINI_PERMITTED_MODEL
    prefer_antigravity_for_complex: bool = True
    agy_timeout_seconds: int = 125
    gemini_timeout_seconds: int = 30
    gemini_max_retries: int = 2
    max_requests_per_run: int = 10
    allow_agy_subprocess: bool = True
    allow_gemini_api: bool = True

    def __post_init__(self) -> None:
        if self.gemini_model != GEMINI_PERMITTED_MODEL:
            raise ValueError(f"Only {GEMINI_PERMITTED_MODEL!r} is permitted for Gemini tasks.")


@dataclass
class AIProviderResult:
    ok: bool
    provider: str  # "antigravity" | "gemini_3_8_flash" | "ai_unavailable"
    model: str
    task_kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""
    latency_ms: int = 0
    error_detail: str = ""
    is_real_ai: bool = False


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
        self._agy_probe_cache: dict[str, Any] | None = None
        self._agy_conversation_id: str | None = None
        self._agy_disabled_reason: str | None = None
        self.event_log: list[dict[str, Any]] = []

    @property
    def requests_remaining(self) -> int:
        return max(0, self.config.max_requests_per_run - self._requests_used)

    def probe_capabilities(self) -> dict[str, Any]:
        """Return safe non-secret diagnostic summary of permitted providers."""
        key = read_gemini_credential()
        agy_ok = False
        agy_detail = "not_found"
        if AGY_EXE_DEFAULT.is_file():
            sha = hashlib.sha256(AGY_EXE_DEFAULT.read_bytes()).hexdigest().lower()
            agy_detail = "sha_verified" if sha == AGY_PINNED_SHA256 else "sha_mismatch"
            if sha == AGY_PINNED_SHA256:
                quota = self._probe_agy_usage()
                agy_ok = bool(quota.get("has_quota"))
                if quota.get("detail"):
                    agy_detail = quota["detail"]
        return {
            "gemini_credential_configured": key is not None,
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
            for grp in groups:
                for b in grp.get("buckets", []):
                    if isinstance(b.get("remaining_fraction"), (int, float)) and b["remaining_fraction"] > 0.02:
                        has_q = True
            self._agy_probe_cache = {"has_quota": has_q, "detail": "quota_available" if has_q else "quota_exhausted"}
        except Exception as exc:
            self._agy_probe_cache = {"has_quota": False, "detail": f"probe_err:{type(exc).__name__}"}
        return self._agy_probe_cache

    def _record_event(self, res: AIProviderResult) -> AIProviderResult:
        self.event_log.append(
            {
                "task_kind": res.task_kind,
                "ok": res.ok,
                "is_real_ai": res.is_real_ai,
                "provider": res.provider,
                "model": res.model,
                "latency_ms": res.latency_ms,
                "error_detail": res.error_detail[:180],
            }
        )
        return res

    def _call_gemini_38_flash(
        self,
        *,
        task_kind: str,
        prompt: str,
        image_paths: list[Path] | None = None,
        response_schema: dict[str, Any] | None = None,
        max_output_tokens: int = 2048,
        temperature: float = 0.25,
    ) -> AIProviderResult:
        t0 = time.monotonic()
        if not self.config.allow_gemini_api:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=GEMINI_PERMITTED_MODEL,
                task_kind=task_kind,
                error_detail="Gemini API disabled cleanly in offline mode.",
            )
        key = read_gemini_credential()
        if not key:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=GEMINI_PERMITTED_MODEL,
                task_kind=task_kind,
                error_detail="Missing Windows Generic Credential LeafRay/GeminiFree.",
            )
        if self.requests_remaining <= 0:
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=GEMINI_PERMITTED_MODEL,
                task_kind=task_kind,
                error_detail="Per-run AI request budget reached.",
            )

        parts: list[dict[str, Any]] = [{"text": prompt}]
        for img_path in (image_paths or [])[:8]:
            if img_path.is_file() and img_path.stat().st_size <= 1_800_000:
                mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
                parts.append(
                    {
                        "inlineData": {
                            "mimeType": mime,
                            "data": base64.b64encode(img_path.read_bytes()).decode("ascii"),
                        }
                    }
                )

        gen_cfg: dict[str, Any] = {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        }
        if response_schema is not None:
            gen_cfg["responseJsonSchema"] = response_schema

        url = f"{GEMINI_API_BASE}/{GEMINI_PERMITTED_MODEL}:generateContent"
        last_err = ""
        for attempt in range(self.config.gemini_max_retries + 1):
            if self.requests_remaining <= 0:
                break
            body = json.dumps({"contents": [{"parts": parts}], "generationConfig": gen_cfg}).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers={"Content-Type": "application/json", "x-goog-api-key": key},
            )
            try:
                with urllib.request.urlopen(req, timeout=self.config.gemini_timeout_seconds) as resp:
                    raw_json = json.loads(resp.read().decode("utf-8"))
                self._requests_used += 1
                cands = raw_json.get("candidates") or []
                text_out = ""
                if cands:
                    text_out = "".join(
                        p.get("text", "") for p in (cands[0].get("content") or {}).get("parts", [])
                    )
                cleaned = _strip_json_fences(text_out)
                parsed = json.loads(cleaned)
                if not isinstance(parsed, dict):
                    raise ValueError("Expected top-level JSON object")
                return AIProviderResult(
                    ok=True,
                    provider="gemini_3_8_flash",
                    model=GEMINI_PERMITTED_MODEL,
                    task_kind=task_kind,
                    payload=parsed,
                    raw_text=cleaned[:2000],
                    latency_ms=round((time.monotonic() - t0) * 1000),
                    is_real_ai=True,
                )
            except urllib.error.HTTPError as exc:
                err_txt = ""
                try:
                    err_txt = exc.read().decode("utf-8", errors="ignore")[:220]
                except Exception:
                    pass
                last_err = f"{GEMINI_PERMITTED_MODEL} HTTP {exc.code}: {err_txt}"
                if exc.code == 400 and "responseJsonSchema" in gen_cfg:
                    gen_cfg.pop("responseJsonSchema", None)
                    continue
                if exc.code in (429, 500, 502, 503, 504) and attempt < self.config.gemini_max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
            except Exception as exc:
                last_err = f"{GEMINI_PERMITTED_MODEL} {type(exc).__name__}: {str(exc)[:180]}"
                if attempt < self.config.gemini_max_retries:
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
        )

    def _call_antigravity_cli(
        self,
        *,
        task_kind: str,
        prompt: str,
        schema: dict[str, Any],
        image_paths: list[Path] | None = None,
    ) -> AIProviderResult | None:
        if not self.config.allow_agy_subprocess or self._agy_disabled_reason:
            return None
        if not AGY_EXE_DEFAULT.is_file():
            self._agy_disabled_reason = "missing_binary"
            return None
        sha = hashlib.sha256(AGY_EXE_DEFAULT.read_bytes()).hexdigest().lower()
        if sha != AGY_PINNED_SHA256:
            self._agy_disabled_reason = "sha_mismatch"
            return None
        quota = self._probe_agy_usage()
        if not quota.get("has_quota"):
            self._agy_disabled_reason = quota.get("detail", "no_quota")
            return None

        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(prefix="leafray-agy-") as td:
                work = Path(td)
                frames_dir = work / "frames"
                staged_images: list[tuple[int, Path]] = []
                for idx, src in enumerate((image_paths or [])[:8]):
                    src_p = Path(src)
                    if src_p.is_file() and src_p.stat().st_size <= 2_500_000:
                        frames_dir.mkdir(parents=True, exist_ok=True)
                        ext = ".png" if src_p.suffix.lower() == ".png" else ".jpg"
                        dst = frames_dir / f"frame_{idx:02d}{ext}"
                        shutil.copy2(src_p, dst)
                        staged_images.append((idx, dst))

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
                if staged_images:
                    perms["allow"] = [f"read_file({frames_dir.as_posix()}/*)"]
                    trusted.append(str(frames_dir))
                    file_lines = "\n".join(f"- image[{idx}]: {dst.as_posix()}" for idx, dst in staged_images)
                    effective_prompt = (
                        "First inspect ONLY these attached visual frames using read_file before producing your JSON response:\n"
                        f"{file_lines}\n\n"
                        f"{prompt}"
                    )
                else:
                    deny_rules.insert(0, "read_file(*)")

                sp = work / "settings.json"
                sp.write_text(
                    json.dumps(
                        {
                            "agentMode": "",
                            "useG1Credits": False,
                            "modelProvider": "",
                            "toolPermission": "strict",
                            "allowNonWorkspaceAccess": False,
                            "historySize": 0,
                            "trustedWorkspaces": trusted,
                            "permissions": perms,
                        }
                    ),
                    encoding="utf-8",
                )
                timeout_s = max(45, int(self.config.agy_timeout_seconds))
                cmd = [
                    str(AGY_EXE_DEFAULT),
                    "--settings",
                    str(sp),
                ]
                if staged_images:
                    cmd.extend(["--add-dir", str(frames_dir)])
                cmd.extend(
                    [
                        "--disable-slash-commands",
                        "--model",
                        AGY_MODEL_DEFAULT,
                        "--effort",
                        "low",
                        "--print-timeout",
                        f"{timeout_s}s",
                        "--output-format",
                        "json",
                        "--json-schema",
                        json.dumps(schema),
                        "--log-file",
                        str(work / "agy_runtime.log"),
                        "--print",
                        effective_prompt,
                    ]
                )
                proc = subprocess.run(
                    cmd,
                    cwd=td,
                    env=_clean_agy_env(),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    timeout=timeout_s + 20,
                )
                if proc.returncode != 0 or not proc.stdout.strip():
                    self._agy_disabled_reason = f"rc_{proc.returncode}"
                    return AIProviderResult(
                        ok=False,
                        provider="ai_unavailable",
                        model=AGY_MODEL_DEFAULT,
                        task_kind=task_kind,
                        latency_ms=round((time.monotonic() - t0) * 1000),
                        error_detail=f"agy rc={proc.returncode}: {proc.stderr[:160]}",
                    )
                outer = json.loads(proc.stdout)
                if outer.get("conversation_id"):
                    self._agy_conversation_id = str(outer["conversation_id"])
                # Antigravity returns structured_output directly when --json-schema is set
                parsed = outer.get("structured_output")
                if not isinstance(parsed, dict):
                    raw = outer.get("response")
                    if isinstance(raw, str):
                        # Handle occasional duplicate concatenated lines from --json-schema stream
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
                        model=AGY_MODEL_DEFAULT,
                        task_kind=task_kind,
                        latency_ms=round((time.monotonic() - t0) * 1000),
                        error_detail="agy returned unparseable JSON payload",
                    )
                self._requests_used += 1
                return AIProviderResult(
                    ok=True,
                    provider="antigravity",
                    model=AGY_MODEL_DEFAULT,
                    task_kind=task_kind,
                    payload=parsed,
                    raw_text=json.dumps(parsed)[:2000],
                    latency_ms=round((time.monotonic() - t0) * 1000),
                    is_real_ai=True,
                )
        except subprocess.TimeoutExpired:
            self._agy_disabled_reason = "headless_print_timeout"
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=AGY_MODEL_DEFAULT,
                task_kind=task_kind,
                latency_ms=round((time.monotonic() - t0) * 1000),
                error_detail=f"agy subprocess exceeded {self.config.agy_timeout_seconds + 15}s",
            )
        except Exception as exc:
            self._agy_disabled_reason = f"err:{type(exc).__name__}"
            return AIProviderResult(
                ok=False,
                provider="ai_unavailable",
                model=AGY_MODEL_DEFAULT,
                task_kind=task_kind,
                latency_ms=round((time.monotonic() - t0) * 1000),
                error_detail=str(exc)[:180],
            )

    def request_structured(
        self,
        *,
        task_kind: str,
        prompt: str,
        schema: dict[str, Any],
        image_paths: list[Path] | None = None,
        prefer_antigravity: bool = False,
        max_output_tokens: int = 2048,
        temperature: float = 0.25,
    ) -> AIProviderResult:
        """Route structured task between Antigravity (preferred complex) and Gemini 3.8 Flash only."""
        # 1. Preferred path for complex reasoning/art direction/custom synthesis -> Antigravity
        if prefer_antigravity and self.config.prefer_antigravity_for_complex:
            agy_res = self._call_antigravity_cli(
                task_kind=task_kind,
                prompt=prompt,
                schema=schema,
                image_paths=image_paths,
            )
            if agy_res is not None and agy_res.ok:
                return self._record_event(agy_res)

        # 2. Gemini 3.8 Flash (routine & multimodal tasks, or fallback from Antigravity outage)
        gem_res = self._call_gemini_38_flash(
            task_kind=task_kind,
            prompt=prompt,
            image_paths=image_paths,
            response_schema=schema,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )
        if gem_res.ok:
            return self._record_event(gem_res)

        # 3. If Gemini 3.8 Flash failed (e.g. 503) and Antigravity was not yet tried for this task,
        # escalate cleanly to Antigravity (including scoped read_file image access when supplied).
        if not prefer_antigravity and self.config.prefer_antigravity_for_complex:
            agy_res = self._call_antigravity_cli(
                task_kind=task_kind,
                prompt=prompt,
                schema=schema,
                image_paths=image_paths,
            )
            if agy_res is not None and agy_res.ok:
                return self._record_event(agy_res)
            if agy_res is not None:
                gem_res.error_detail = f"{gem_res.error_detail} | Escalated Antigravity: {agy_res.error_detail}"

        return self._record_event(gem_res)
