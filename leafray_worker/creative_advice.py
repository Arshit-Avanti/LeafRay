"""Bounded creative advice shared by local, manual, and optional provider routes."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import WorkerError, WorkerFailure
from .templates import AspectChoice

FREE_MODEL = "gemini-3.8-flash"
MAX_RESPONSE_BYTES = 32 * 1024
SUPPORTED = ("creative_advice",)


class AdviceModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class CreativeAdvice(AdviceModel):
    pacing: Literal["template", "brisk", "measured"]
    transitions: Literal["template", "cuts_only"]


class CreativeSignals(AdviceModel):
    """The only network input. It contains no media, descriptions, IDs, or user text."""

    aspect_ratio: AspectChoice
    format: Literal["continuity", "montage", "general"]
    clip_count: int = Field(ge=1, le=8)
    target_seconds: int = Field(ge=3, le=300)
    has_source_audio: bool


@dataclass(frozen=True)
class AdviceReceipt:
    advice: CreativeAdvice
    provider: str
    model: str
    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True)
class FreeTierGrant:
    """Issued explicitly by a trusted operator integration after verifying project tier and pricing."""

    expires_at: datetime
    max_requests: int
    fixture_class: Literal["approved_public", "approved_synthetic"]

    def valid(self) -> bool:
        now = datetime.now(timezone.utc)
        return (
            self.expires_at.tzinfo is not None
            and now < self.expires_at <= now + timedelta(hours=24)
            and 1 <= self.max_requests <= 8
            and self.fixture_class in ("approved_public", "approved_synthetic")
        )


def read_windows_key() -> str:
    """Read the one designated Generic Credential through Windows Credential Manager."""
    import pywintypes
    import win32cred

    try:
        credential = win32cred.CredRead("LeafRay/GeminiFree", win32cred.CRED_TYPE_GENERIC)
        blob = credential["CredentialBlob"]
        key = blob.decode("utf-16-le").rstrip("\0") if isinstance(blob, bytes) else blob
        if (
            not isinstance(key, str) or not 8 <= len(key) <= 128 or not key.isascii()
            or not all(c.isalnum() or c in "-_." for c in key)
        ):
            raise ValueError
        return key
    except (KeyError, ValueError, TypeError, pywintypes.error):
        raise WorkerError(WorkerFailure.UNAUTHORIZED) from None


def advice_schema() -> dict:
    return CreativeAdvice.model_json_schema()


def validate_manual_advice(payload: str) -> CreativeAdvice:
    if len(payload) > 4096:
        raise WorkerError(WorkerFailure.INVALID_INPUT)
    try:
        return CreativeAdvice.model_validate_json(payload)
    except ValidationError:
        raise WorkerError(WorkerFailure.INVALID_INPUT) from None


class GeminiFreeAdvice:
    """Text-only structured output, with no retries or cross-provider fallback."""

    capabilities = SUPPORTED

    def __init__(self, grant: FreeTierGrant, *, transport: httpx.AsyncBaseTransport | None = None):
        self.grant = grant
        self._attempts = 0
        self._closed = False
        self._lock = asyncio.Lock()
        self._transport = transport
        self.diagnostic: str | None = None

    @property
    def available(self) -> bool:
        return not self._closed and self._attempts < self.grant.max_requests and self.grant.valid()

    def revoke(self) -> None:
        self._closed = True

    async def advise(self, signals: CreativeSignals) -> AdviceReceipt:
        async with self._lock:
            self.diagnostic = None
            if not self.available:
                raise WorkerError(WorkerFailure.DENIED)
            # Revalidate data to rule out subclasses carrying additional fields.
            signals = CreativeSignals.model_validate(signals.model_dump())
            key = read_windows_key()
            self._attempts += 1
            request = {
                "contents": [{"parts": [{"text": (
                    "Recommend pacing and transition policy for these bounded editing signals. "
                    "Return only the requested JSON fields. " + signals.model_dump_json()
                )}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseJsonSchema": advice_schema(),
                    "maxOutputTokens": 1024,
                    "thinkingConfig": {"thinkingLevel": "low"},
                },
            }
            max_tries = 3 if self._transport is None else 1
            for retry_idx in range(max_tries):
                try:
                    async with asyncio.timeout(15), httpx.AsyncClient(
                        timeout=httpx.Timeout(10.0, connect=4.0),
                        follow_redirects=False, trust_env=False, transport=self._transport,
                    ) as client:
                        async with client.stream(
                            "POST", f"https://generativelanguage.googleapis.com/v1beta/models/{FREE_MODEL}:generateContent",
                            json=request, headers={"x-goog-api-key": key},
                        ) as response:
                            if response.status_code != 200:
                                self.diagnostic = f"http_{response.status_code}"
                            if response.status_code == 503 and retry_idx + 1 < max_tries:
                                await asyncio.sleep(0.8 * (retry_idx + 1))
                                continue
                            if response.status_code == 429:
                                self.revoke()
                                raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                            if response.status_code in (401, 403):
                                self.revoke()
                                raise WorkerError(WorkerFailure.UNAUTHORIZED)
                            if response.status_code in (400, 404):
                                failure = WorkerFailure.INVALID_INPUT if response.status_code == 400 else WorkerFailure.NOT_FOUND
                                raise WorkerError(failure)
                            if response.status_code != 200:
                                raise WorkerError(WorkerFailure.TASK_FAILED)
                            raw = bytearray()
                            async for data in response.aiter_bytes(chunk_size=8192):
                                if len(raw) + len(data) > MAX_RESPONSE_BYTES:
                                    raise WorkerError(WorkerFailure.RESOURCE_BLOCKED)
                                raw.extend(data)
                            break
                except (TimeoutError, httpx.TimeoutException):
                    if retry_idx + 1 < max_tries:
                        await asyncio.sleep(0.8 * (retry_idx + 1))
                        continue
                    self.diagnostic = "deadline_exceeded"
                    raise WorkerError(WorkerFailure.TASK_TIMEOUT) from None
                except httpx.HTTPError:
                    if retry_idx + 1 < max_tries:
                        await asyncio.sleep(0.8 * (retry_idx + 1))
                        continue
                    self.diagnostic = "transport_error"
                    raise WorkerError(WorkerFailure.TASK_FAILED) from None
            try:

                if self._closed or not self.grant.valid():
                    raise WorkerError(WorkerFailure.DENIED)
                message = json.loads(raw)
                candidate = message["candidates"][0]
                finish = candidate.get("finishReason")
                if finish != "STOP":
                    self.diagnostic = {
                        "MAX_TOKENS": "finish_max_tokens", "SAFETY": "finish_safety",
                        "RECITATION": "finish_recitation",
                    }.get(finish, "finish_unknown") if isinstance(finish, str) else "finish_unknown"
                    raise ValueError
                parts = candidate["content"]["parts"]
                text = "".join(part["text"] for part in parts if not part.get("thought") and "text" in part)
                try:
                    advice = validate_manual_advice(text)
                except WorkerError:
                    self.diagnostic = "invalid_structured_output"
                    raise
                usage = message.get("usageMetadata", {})
                tokens = (usage.get("promptTokenCount"), usage.get("candidatesTokenCount"))
                if any(n is not None and (type(n) is not int or n < 0) for n in tokens):
                    raise ValueError
                return AdviceReceipt(advice, "gemini-developer-api", FREE_MODEL, *tokens)
            except (KeyError, TypeError, ValueError, IndexError, RecursionError, AttributeError):
                self.diagnostic = self.diagnostic or "invalid_response"
                raise WorkerError(WorkerFailure.TASK_FAILED) from None

