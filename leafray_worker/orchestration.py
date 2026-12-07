"""Provider-independent agent orchestration foundation (planning separated from execution)."""

from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import WorkerError, WorkerFailure


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    task_type: Literal["noop_echo", "synthetic_probe", "synthetic_preview"]
    rationale: str = Field(min_length=1, max_length=200)
    payload: dict[str, object]


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    prompt: str = Field(min_length=1, max_length=500)
    allow_cloud: bool = False


class PlanProposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider_id: str
    is_test_adapter: bool = False
    requires_approval: bool = True
    steps: list[PlanStep] = Field(min_length=1, max_length=10)


@dataclass(frozen=True)
class ProviderDescriptor:
    provider_id: str
    kind: Literal[
        "antigravity_hydrogen",
        "gemini_free",
        "deterministic_local",
        "local_model",
        "codex_dev",
    ]
    available: bool
    requires_network: bool
    quota_policy: str
    is_test_adapter: bool = False
    development_only: bool = False


class AgentProvider(Protocol):
    descriptor: ProviderDescriptor

    def plan(self, request: PlanRequest) -> PlanProposal:
        ...


class DeterministicLocalProvider:
    """Offline deterministic planner; requires no external AI or network."""

    descriptor = ProviderDescriptor(
        provider_id="deterministic-local-v1",
        kind="deterministic_local",
        available=True,
        requires_network=False,
        quota_policy="unlimited_local",
        is_test_adapter=False,
    )

    def plan(self, request: PlanRequest) -> PlanProposal:
        return PlanProposal(
            provider_id=self.descriptor.provider_id,
            is_test_adapter=False,
            requires_approval=False,
            steps=[
                PlanStep(
                    task_type="noop_echo",
                    rationale="Deterministic local plan verification step",
                    payload={"message": request.prompt[:64], "steps": 2, "step_delay_seconds": 0.01},
                )
            ],
        )


@dataclass
class UnconfiguredExternalProvider:
    """Fail-closed placeholder for external/optional providers until verified and authorized."""

    descriptor: ProviderDescriptor

    def plan(self, request: PlanRequest) -> PlanProposal:
        if not request.allow_cloud or not self.descriptor.available:
            raise WorkerError(WorkerFailure.DENIED)
        raise WorkerError(WorkerFailure.DENIED)


class OrchestrationRouter:
    """Separates untrusted plan proposals from authorized worker execution."""

    def __init__(self) -> None:
        self._providers: dict[str, AgentProvider] = {}
        self.register(DeterministicLocalProvider())
        self.register(
            UnconfiguredExternalProvider(
                ProviderDescriptor(
                    provider_id="antigravity-hydrogen",
                    kind="antigravity_hydrogen",
                    available=False,
                    requires_network=True,
                    quota_policy="included_hydrogen_only_no_credit_fallback",
                )
            )
        )
        self.register(
            UnconfiguredExternalProvider(
                ProviderDescriptor(
                    provider_id="gemini-free-api",
                    kind="gemini_free",
                    available=False,
                    requires_network=True,
                    quota_policy="explicit_free_tier_allowlist_only",
                )
            )
        )
        self.register(
            UnconfiguredExternalProvider(
                ProviderDescriptor(
                    provider_id="local-model-slot",
                    kind="local_model",
                    available=False,
                    requires_network=False,
                    quota_policy="checksum_pinned_local_slot",
                )
            )
        )
        self.register(
            UnconfiguredExternalProvider(
                ProviderDescriptor(
                    provider_id="codex-dev",
                    kind="codex_dev",
                    available=False,
                    requires_network=True,
                    quota_policy="development_only_never_production",
                    development_only=True,
                )
            )
        )

    def register(self, provider: AgentProvider) -> None:
        self._providers[provider.descriptor.provider_id] = provider

    def list_providers(self) -> list[dict]:
        return [
            {
                "provider_id": p.descriptor.provider_id,
                "kind": p.descriptor.kind,
                "available": p.descriptor.available,
                "requires_network": p.descriptor.requires_network,
                "quota_policy": p.descriptor.quota_policy,
                "is_test_adapter": p.descriptor.is_test_adapter,
                "development_only": p.descriptor.development_only,
            }
            for p in self._providers.values()
        ]

    def generate_plan(self, request: PlanRequest, preferred_provider: str | None = None) -> PlanProposal:
        """Request a bounded plan, falling back to deterministic local execution when external providers are unavailable."""
        provider = self._providers.get(preferred_provider or "deterministic-local-v1")
        if provider is None or provider.descriptor.development_only:
            raise WorkerError(WorkerFailure.DENIED)
        if not provider.descriptor.available or (provider.descriptor.requires_network and not request.allow_cloud):
            provider = self._providers["deterministic-local-v1"]
        raw_proposal = provider.plan(request)
        try:
            return PlanProposal.model_validate(raw_proposal)
        except ValidationError:
            raise WorkerError(WorkerFailure.INVALID_INPUT) from None
