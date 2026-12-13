"""Reusable zero-secret multi-provider catalog discovery and minimal free-tier verification.

Supports:
- LeafRay/GeminiFree & LeafRay/GeminiFree2 (strictly gemini-3.8-flash)
- LeafRay/Groq (https://api.groq.com/openai/v1)
- LeafRay/OpenRouter (https://openrouter.ai/api/v1, strictly :free / 0-cost models)
- LeafRay/NVIDIA (https://integrate.api.nvidia.com/v1)
- LeafRay/SambaNova (https://api.sambanova.ai/v1)
- Existing Antigravity CLI (agy.exe)

Never logs, prints, or returns API keys. Never initiates paid requests or paid fallback.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request
import wave

from leafray_stack.autonomous.ai_provider import (
    AGY_EXE_DEFAULT,
    AGY_PINNED_SHA256S,
    GEMINI_API_BASE,
    GEMINI_PERMITTED_MODEL,
    _clean_agy_env,
    read_gemini_credential,
)


PROVIDER_ENDPOINTS: dict[str, dict[str, str]] = {
    "LeafRay/Groq": {
        "name": "Groq",
        "models_url": "https://api.groq.com/openai/v1/models",
        "chat_url": "https://api.groq.com/openai/v1/chat/completions",
        "audio_url": "https://api.groq.com/openai/v1/audio/transcriptions",
    },
    "LeafRay/OpenRouter": {
        "name": "OpenRouter",
        "key_url": "https://openrouter.ai/api/v1/key",
        "models_url": "https://openrouter.ai/api/v1/models",
        "chat_url": "https://openrouter.ai/api/v1/chat/completions",
    },
    "LeafRay/NVIDIA": {
        "name": "NVIDIA NIM",
        "models_url": "https://integrate.api.nvidia.com/v1/models",
        "chat_url": "https://integrate.api.nvidia.com/v1/chat/completions",
    },
    "LeafRay/SambaNova": {
        "name": "SambaNova",
        "models_url": "https://api.sambanova.ai/v1/models",
        "chat_url": "https://api.sambanova.ai/v1/chat/completions",
    },
}


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout_s: int = 20,
) -> tuple[int, dict[str, Any], dict[str, str], float, str]:
    merged_headers = {"User-Agent": "LeafRay-Client/1.0"}
    if headers:
        merged_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=merged_headers, method=method)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            lat = round((time.monotonic() - t0) * 1000, 1)
            return int(resp.status), json.loads(raw) if raw.strip() else {}, hdrs, lat, ""
    except urllib.error.HTTPError as exc:
        lat = round((time.monotonic() - t0) * 1000, 1)
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="ignore")[:260]
        except Exception:
            pass
        return int(exc.code), {}, {k.lower(): v for k, v in (exc.headers or {}).items()}, lat, err_body or f"HTTP {exc.code}"
    except Exception as exc:
        lat = round((time.monotonic() - t0) * 1000, 1)
        return 0, {}, {}, lat, f"{type(exc).__name__}: {str(exc)[:180]}"


def _synthetic_png_b64() -> str:
    """Create a tiny valid 64x64 RGB PNG in memory using stdlib zlib."""
    import zlib

    w, h = 64, 64
    rows = []
    for y in range(h):
        row = bytearray([0])
        for x in range(w):
            is_center = (x - 32) ** 2 + (y - 32) ** 2 <= 14 ** 2
            row.extend((220, 160, 60) if is_center else (30, 50, 90))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )
    return base64.b64encode(png).decode("ascii")


def _synthetic_wav_bytes(duration_s: float = 1.0, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = int(duration_s * sample_rate)
        wf.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


def fetch_all_catalogs() -> dict[str, Any]:
    """Query read-only model catalogs & key metadata across all 6 credential targets + agy."""
    out: dict[str, Any] = {}

    # 1. Gemini Free & Gemini Free 2 (strictly gemini-3.8-flash metadata only)
    for tgt in ("LeafRay/GeminiFree", "LeafRay/GeminiFree2"):
        key = read_gemini_credential(tgt)
        if not key:
            out[tgt] = {"credential_present": False, "auth_ok": False, "error": "missing_credential"}
            continue
        code, data, _, lat, err = _http_json(
            f"{GEMINI_API_BASE}/{GEMINI_PERMITTED_MODEL}",
            headers={"x-goog-api-key": key},
        )
        out[tgt] = {
            "credential_present": True,
            "auth_ok": code == 200,
            "status_code": code,
            "latency_ms": lat,
            "permitted_model": GEMINI_PERMITTED_MODEL,
            "model_name": data.get("name"),
            "input_token_limit": data.get("inputTokenLimit"),
            "output_token_limit": data.get("outputTokenLimit"),
            "error": err,
        }

    # 2. OpenAI-compatible providers (Groq, OpenRouter, NVIDIA, SambaNova)
    for tgt, cfg in PROVIDER_ENDPOINTS.items():
        key = read_gemini_credential(tgt)
        if not key:
            out[tgt] = {"credential_present": False, "auth_ok": False, "error": "missing_credential"}
            continue
        hdrs = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
        if tgt == "LeafRay/OpenRouter":
            hdrs["HTTP-Referer"] = "https://leafray.local"
            hdrs["X-Title"] = "LeafRay-Audit"
            kcode, kdata, _, klat, kerr = _http_json(cfg["key_url"], headers=hdrs)
            mcode, mdata, mhdrs, mlat, merr = _http_json(cfg["models_url"], headers=hdrs)
            models = mdata.get("data") or []
            free_models = []
            meta_models = []
            nemotron_models = []
            for m in models:
                mid = str(m.get("id") or "")
                pr = m.get("pricing") or {}
                is_free = mid.endswith(":free") or (str(pr.get("prompt")) == "0" and str(pr.get("completion")) == "0")
                arch = m.get("architecture") or {}
                entry = {
                    "id": mid,
                    "free": is_free,
                    "context_length": m.get("context_length"),
                    "input_modalities": arch.get("input_modalities"),
                    "output_modalities": arch.get("output_modalities"),
                    "supported_parameters": m.get("supported_parameters"),
                }
                if is_free:
                    free_models.append(entry)
                if "meta-llama" in mid.lower() or mid.lower().startswith("meta/"):
                    meta_models.append(entry)
                if "nemotron" in mid.lower():
                    nemotron_models.append(entry)
            out[tgt] = {
                "credential_present": True,
                "auth_ok": kcode == 200 and mcode == 200,
                "key_status": kcode,
                "key_info": (kdata.get("data") if isinstance(kdata, dict) else {}),
                "models_status": mcode,
                "latency_ms": mlat,
                "total_models": len(models),
                "free_models_count": len(free_models),
                "free_models": free_models,
                "meta_free_models": [m for m in meta_models if m["free"]],
                "meta_all_count": len(meta_models),
                "nemotron_models": nemotron_models,
                "error": kerr or merr,
            }
        else:
            mcode, mdata, mhdrs, mlat, merr = _http_json(cfg["models_url"], headers=hdrs)
            models = mdata.get("data") or []
            ids = [str(m.get("id") or "") for m in models]
            rl = {k: v for k, v in mhdrs.items() if "ratelimit" in k or "retry" in k}
            out[tgt] = {
                "credential_present": True,
                "auth_ok": mcode == 200,
                "status_code": mcode,
                "latency_ms": mlat,
                "total_models": len(ids),
                "model_ids": sorted(ids),
                "nemotron_ids": sorted([i for i in ids if "nemotron" in i.lower()]),
                "vision_or_vl_ids": sorted([i for i in ids if any(t in i.lower() for t in ("vl", "vision", "maverick", "scout", "multimodal", "omni", "pixtral", "phi-4-multimodal", "gemma-3"))]),
                "audio_ids": sorted([i for i in ids if "whisper" in i.lower() or "audio" in i.lower()]),
                "ratelimit_headers": rl,
                "error": merr,
            }

    # 3. Antigravity CLI
    agy_info: dict[str, Any] = {"present": AGY_EXE_DEFAULT.is_file()}
    if AGY_EXE_DEFAULT.is_file():
        sha = hashlib.sha256(AGY_EXE_DEFAULT.read_bytes()).hexdigest().lower()
        agy_info["sha_verified"] = sha in AGY_PINNED_SHA256S
        try:
            p = subprocess.run(
                [str(AGY_EXE_DEFAULT), "usage", "--json"],
                env=_clean_agy_env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=22,
            )
            agy_info["usage_rc"] = p.returncode
            if p.returncode == 0 and p.stdout.strip():
                data = json.loads(p.stdout)
                agy_info["groups"] = (data.get("command") or {}).get("data", {}).get("groups", [])
        except Exception as exc:
            agy_info["error"] = f"{type(exc).__name__}: {exc}"
    out["AntigravityCLI"] = agy_info
    return out


def test_openai_chat(
    target: str,
    model_id: str,
    *,
    image_b64: str | None = None,
    structured_json: bool = True,
    max_tokens: int = 96,
    timeout_s: int = 30,
) -> dict[str, Any]:
    """Run a single minimal chat inference test against an OpenAI-compatible target."""
    key = read_gemini_credential(target)
    if not key:
        return {"ok": False, "error": "missing_credential"}
    cfg = PROVIDER_ENDPOINTS[target]
    if target == "LeafRay/OpenRouter":
        # Safety gate: refuse non-free OpenRouter model IDs unless explicitly :free
        if ":free" not in model_id:
            return {"ok": False, "error": "refused_non_free_openrouter_model"}

    hdrs = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if target == "LeafRay/OpenRouter":
        hdrs["HTTP-Referer"] = "https://leafray.local"
        hdrs["X-Title"] = "LeafRay-Audit"

    if image_b64:
        content: Any = [
            {"type": "text", "text": 'Inspect this synthetic image and return strictly JSON {"shape":"circle","ok":true}.'},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
        ]
    else:
        content = 'Return strictly valid JSON: {"status":"ok","num":7}'

    payload: dict[str, Any] = {
        "model": model_id,
        "messages": [{"role": "user", "content": content}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    if structured_json:
        payload["response_format"] = {"type": "json_object"}

    code, data, resp_hdrs, lat, err = _http_json(
        cfg["chat_url"],
        method="POST",
        headers=hdrs,
        body=json.dumps(payload).encode("utf-8"),
        timeout_s=timeout_s,
    )
    if code == 400 and structured_json and ("response_format" in err.lower() or "json_object" in err.lower() or "unsupported" in err.lower()):
        payload.pop("response_format", None)
        code, data, resp_hdrs, lat, err = _http_json(
            cfg["chat_url"],
            method="POST",
            headers=hdrs,
            body=json.dumps(payload).encode("utf-8"),
            timeout_s=timeout_s,
        )

    txt = ""
    if code == 200:
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message") or {}
            txt = str(msg.get("content") or "")[:160]
    return {
        "target": target,
        "model": model_id,
        "ok": code == 200 and bool(txt),
        "status_code": code,
        "latency_ms": lat,
        "response_preview": txt,
        "ratelimit": {k: v for k, v in resp_hdrs.items() if "ratelimit" in k or "x-openrouter" in k},
        "error": err,
    }


def test_groq_audio(model_id: str = "whisper-large-v3-turbo", timeout_s: int = 25, *,
                    synthetic_clip: bytes | None = None, free_plan_confirmed=False,
                    transfer_authorized=False) -> dict[str, Any]:
    """The existing silence test or a separately approved synthetic speech fixture."""
    speech = synthetic_clip is not None
    if speech:
        from hashlib import sha256
        if (free_plan_confirmed is not True or transfer_authorized is not True
                or model_id != "whisper-large-v3-turbo"
                or sha256(synthetic_clip).hexdigest() != "854248479a724e5f4045bc6e3e4d2d109a2a22fb54c4d2c6f780eaacce197742"):
            raise PermissionError("Unapproved audio or account")
    key = read_gemini_credential("LeafRay/Groq")
    if not key:
        return {"ok": False, "error": "missing_credential"}
    wav_bytes = synthetic_clip if speech else _synthetic_wav_bytes()
    boundary = "----LeafRayBoundary7d9f2a"
    fields = {"model": model_id, "response_format": "json"}
    if speech:
        fields.update({"response_format": "verbose_json", "timestamp_granularities[]": "word", "prompt": "Hindi and English code-switching. Preserve English words in Latin script and Hindi in Devanagari."})
    header = "".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
                     for name, value in fields.items())
    body = (header + f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="probe.wav"\r\n'
            'Content-Type: audio/wav\r\n\r\n').encode() + wav_bytes + f"\r\n--{boundary}--\r\n".encode()

    code, data, hdrs, lat, err = _http_json(
        PROVIDER_ENDPOINTS["LeafRay/Groq"]["audio_url"],
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        body=body,
        timeout_s=timeout_s,
    )
    aligned = []
    if speech and code == 200:
        from .speech_edit import align_words
        aligned = align_words(data.get("words", []), wav_bytes)
    return {
        **({"words": data.get("words", []), "aligned_words": aligned} if aligned else {}),
        "target": "LeafRay/Groq",
        "model": model_id,
        "ok": code == 200,
        "status_code": code,
        "latency_ms": lat,
        "response_preview": json.dumps(data)[:160] if data else "",
        "ratelimit": {k: v for k, v in hdrs.items() if "ratelimit" in k},
        "error": err,
    }


def test_gemini_38_flash(target: str, *, image_b64: str | None = None, timeout_s: int = 25) -> dict[str, Any]:
    """Test Gemini 3.8 Flash strictly (minimal request, no fallback)."""
    key = read_gemini_credential(target)
    if not key:
        return {"ok": False, "error": "missing_credential"}
    parts: list[dict[str, Any]] = [{"text": 'Return strictly JSON: {"status":"ok","num":7}'}]
    if image_b64:
        parts.append({"inline_data": {"mime_type": "image/png", "data": image_b64}})
    body = json.dumps({
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"maxOutputTokens": 64, "temperature": 0.0, "responseMimeType": "application/json"},
    }).encode("utf-8")
    code, data, _, lat, err = _http_json(
        f"{GEMINI_API_BASE}/{GEMINI_PERMITTED_MODEL}:generateContent",
        method="POST",
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        body=body,
        timeout_s=timeout_s,
    )
    txt = ""
    if code == 200:
        cands = data.get("candidates") or []
        if cands:
            p = (cands[0].get("content") or {}).get("parts") or []
            if p:
                txt = str(p[0].get("text") or "")[:160]
    return {
        "target": target,
        "model": GEMINI_PERMITTED_MODEL,
        "ok": code == 200 and bool(txt),
        "status_code": code,
        "latency_ms": lat,
        "response_preview": txt,
        "error": err,
    }
