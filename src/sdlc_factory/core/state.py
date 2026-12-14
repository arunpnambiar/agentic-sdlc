"""Durable run state. Every transition is persisted with optimistic concurrency (``version``),
so any stateless worker replica can resume a run after a crash or an approval wait.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from sdlc_factory.stack.detector import StackProfile


def _now() -> datetime:
    return datetime.now(UTC)


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_HUMAN = "awaiting_human"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


TERMINAL_STEP = {StepStatus.SUCCEEDED, StepStatus.FAILED, StepStatus.SKIPPED}


class WorkRequest(BaseModel):
    kind: Literal[
        "feature",
        "bugfix",
        "refactor",
        "migration",
        "tests",
        "review",
        "incident",
        "discovery",
        "upgrade",
        "document",
        "performance",
        "specify",
        "launch",
    ]
    title: str
    description: str = ""
    repo_path: str
    base_ref: str = "HEAD"
    jira_key: str | None = None
    figma_url: str | None = None
    sentry_issue: str | None = None
    environment: Literal["sandbox", "dev", "staging", "production"] = "dev"
    constraints: list[str] = Field(default_factory=list)


class Attempt(BaseModel):
    n: int
    started_at: datetime = Field(default_factory=_now)
    finished_at: datetime | None = None
    outcome: str = "running"
    verification: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    checkpoint: str | None = None


class PlanStep(BaseModel):
    id: str
    skill: str
    goal: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    depends_on: list[str] = Field(default_factory=list)
    status: StepStatus = StepStatus.PENDING
    attempts: list[Attempt] = Field(default_factory=list)
    output: dict[str, Any] | None = None
    spawned_by: str | None = None  # handoff provenance


class RunState(BaseModel):
    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    request: WorkRequest
    status: RunStatus = RunStatus.PENDING
    stack: StackProfile | None = None
    plan: list[PlanStep] = Field(default_factory=list)
    plan_rationale: str = ""
    base_commit: str | None = None  # the commit the plan was made against
    approved_steps: list[str] = Field(default_factory=list)  # code steps a person allowed to run
    plan_feedback: list[str] = Field(default_factory=list)  # what they asked to change, oldest first
    workspace: str | None = None
    branch: str | None = None
    artifacts: dict[str, Any] = Field(default_factory=dict)
    errors: list[dict[str, Any]] = Field(default_factory=list)
    version: int = 0
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)

    def step(self, step_id: str) -> PlanStep:
        return next(s for s in self.plan if s.id == step_id)

    def ready_steps(self) -> list[PlanStep]:
        done = {s.id for s in self.plan if s.status is StepStatus.SUCCEEDED}
        return [s for s in self.plan if s.status is StepStatus.PENDING and set(s.depends_on) <= done]

    def outputs_for(self, step: PlanStep) -> dict[str, Any]:
        """Upstream outputs a step may consume (only its declared dependencies: explicit data flow)."""
        return {d: self.step(d).output for d in step.depends_on if self.step(d).output is not None}
