"""Typed domain exceptions.

Every error carries a stable machine-readable ``code`` and a ``retryable`` flag so that the
retry layer, the circuit breaker and the orchestrator's refine loop can make decisions
without string-matching messages.
"""

from __future__ import annotations

from typing import Any


class FactoryError(Exception):
    code: str = "FACTORY_ERROR"
    retryable: bool = False

    def __init__(self, message: str, *, context: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.context = context or {}

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "retryable": self.retryable, **self.context}


# --- configuration ---------------------------------------------------------------------------
class ConfigError(FactoryError):
    code = "CONFIG_INVALID"


# --- discovery / skills ----------------------------------------------------------------------
class StackDetectionError(FactoryError):
    code = "STACK_DETECTION_FAILED"


class SkillNotFoundError(FactoryError):
    code = "SKILL_NOT_FOUND"


class SkillOutputInvalidError(FactoryError):
    """Model produced output that violates the skill's output schema (self-correctable)."""

    code = "SKILL_OUTPUT_INVALID"
    retryable = True


class SkillBudgetExceededError(FactoryError):
    code = "SKILL_BUDGET_EXCEEDED"


class PlanInvalidError(FactoryError):
    code = "PLAN_INVALID"
    retryable = True


class HandoffRejectedError(FactoryError):
    code = "HANDOFF_REJECTED"


# --- MCP / tools -----------------------------------------------------------------------------
class ToolNotFoundError(FactoryError):
    code = "TOOL_NOT_FOUND"


class PolicyDeniedError(FactoryError):
    code = "POLICY_DENIED"


class GuardViolationError(PolicyDeniedError):
    code = "GUARD_VIOLATION"


class ApprovalRejectedError(FactoryError):
    code = "APPROVAL_REJECTED"


class ApprovalTimeoutError(FactoryError):
    code = "APPROVAL_TIMEOUT"


class MCPTransportError(FactoryError):
    """Connection-level failure talking to an MCP server (network, process crash, 5xx)."""

    code = "MCP_TRANSPORT"
    retryable = True


class CircuitOpenError(FactoryError):
    """Fail-fast: the downstream dependency is currently considered unhealthy."""

    code = "CIRCUIT_OPEN"
    retryable = False


# --- verification ----------------------------------------------------------------------------
class VerificationFailedError(FactoryError):
    code = "VERIFICATION_FAILED"
    retryable = True


class SandboxViolationError(FactoryError):
    code = "SANDBOX_VIOLATION"


class LLMProviderError(FactoryError):
    code = "LLM_PROVIDER"
    retryable = True
