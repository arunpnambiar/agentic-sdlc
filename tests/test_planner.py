"""Plan ordering rules: discovery before code changes, devsecops after everything."""

from __future__ import annotations

from pathlib import Path

import pytest

from sdlc_factory.core.errors import HandoffRejectedError
from sdlc_factory.core.orchestrator import Orchestrator
from sdlc_factory.core.planner import TemplatePlanner, task_inputs, validate_plan
from sdlc_factory.core.state import PlanStep, RunState, StepStatus, WorkRequest
from sdlc_factory.llm.provider import ScriptedProvider
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway
from sdlc_factory.mcp.policy import PolicyDoc, PolicyEngine
from sdlc_factory.persistence.store import SQLiteStateStore


def new_state(kind: str) -> RunState:
    return RunState(request=WorkRequest(kind=kind, title="t", repo_path="."))


def plan(kind: str, *spec: tuple[str, str, list[str]]) -> list[PlanStep]:
    state = new_state(kind)
    return [PlanStep(id=i, skill=s, goal=i, depends_on=d, inputs=task_inputs(state, i)) for i, s, d in spec]


def errors(registry, kind: str, *spec: tuple[str, str, list[str]]) -> str:
    return "; ".join(validate_plan(plan(kind, *spec), registry, max_steps=24, kind=kind))


def test_code_change_without_discovery_is_rejected(registry) -> None:
    assert "must depend on reverse-engineering" in errors(registry, "feature", ("impl", "code-generation", []))


def test_discovery_may_be_indirect(registry) -> None:
    assert not errors(
        registry,
        "feature",
        ("discover", "reverse-engineering", []),
        ("design", "system-design", ["discover"]),
        ("impl", "code-generation", ["design"]),
    )


def test_review_needs_no_discovery(registry) -> None:
    assert not errors(registry, "review", ("review", "clean-design-review", []))


def test_incident_triage_counts_as_discovery_only_for_incidents(registry) -> None:
    spec = (("triage", "incident-triage", []), ("impl", "code-generation", ["triage"]))
    assert not errors(registry, "incident", *spec)
    assert "must depend on" in errors(registry, "bugfix", *spec)


def test_devsecops_must_wait_for_every_step(registry) -> None:
    message = errors(
        registry,
        "bugfix",
        ("discover", "reverse-engineering", []),
        ("impl", "code-generation", ["discover"]),
        ("ship", "devsecops", ["discover"]),
    )
    assert "must be last" in message and "impl" in message


def test_only_one_devsecops_step(registry) -> None:
    message = errors(
        registry,
        "bugfix",
        ("discover", "reverse-engineering", []),
        ("ship", "devsecops", ["discover"]),
        ("again", "devsecops", ["ship"]),
    )
    assert "only one devsecops" in message


def handoff_setup(tmp_path: Path, registry, conventions) -> tuple[Orchestrator, RunState]:
    orch = Orchestrator(
        registry=registry,
        planner=TemplatePlanner(),
        llm=ScriptedProvider({}),
        store=SQLiteStateStore(tmp_path / "factory.db"),
        shared_gateway=MCPGateway(MCPConfig(servers={}), PolicyEngine(PolicyDoc(rules=[]))),
        conventions=conventions,
    )
    state = new_state("bugfix")
    state.plan = plan(
        "bugfix",
        ("discover", "reverse-engineering", []),
        ("impl", "code-generation", ["discover"]),
        ("ship", "devsecops", ["impl"]),
    )
    return orch, state


def test_devsecops_waits_for_a_handoff(tmp_path: Path, registry, conventions) -> None:
    orch, state = handoff_setup(tmp_path, registry, conventions)
    orch._add_handoff(state, state.step("impl"), registry.get("code-generation"), {"to": "observability"})
    assert "impl-to-observability" in state.step("ship").depends_on


def test_handoff_after_devsecops_started_is_rejected(tmp_path: Path, registry, conventions) -> None:
    orch, state = handoff_setup(tmp_path, registry, conventions)
    state.step("ship").status = StepStatus.SUCCEEDED
    with pytest.raises(HandoffRejectedError):
        orch._add_handoff(state, state.step("impl"), registry.get("code-generation"), {"to": "observability"})
    assert len(state.plan) == 3
