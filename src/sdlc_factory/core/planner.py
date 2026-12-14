"""Planning: turn a WorkRequest + StackProfile into a validated DAG of skill steps.

``LLMPlanner`` (orchestrator prompt, planner-tier model) proposes; ``validate_plan`` disposes.
Invalid plans are bounced back with errors; after N failures we fall back to the deterministic
``TemplatePlanner`` so a run never stalls on planning.
"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path
from typing import Any, Protocol

from sdlc_factory.core.errors import FactoryError, PlanInvalidError
from sdlc_factory.core.state import PlanStep, RunState
from sdlc_factory.llm.provider import LLMProvider, ToolSpec
from sdlc_factory.observability.logging import get_logger
from sdlc_factory.skills.registry import SkillRegistry

log = get_logger(__name__)
StepSpec = tuple[str, str, str, list[str]]  # (id, skill, goal, depends_on)

DISCOVERY_SKILL = "reverse-engineering"
SHIP_SKILL = "devsecops"
# These write requirements, specs and release decisions, not application code.
DOCUMENT_ONLY_SKILLS = frozenset(
    {"idea-refinement", "requirements-interview", "specification", "task-planning", "shipping-launch"}
)
# These may run before the plan is approved; the orchestrator checks that they only changed documents.
NO_APPROVAL_SKILLS = DOCUMENT_ONLY_SKILLS | {"baseline-docs", "documentation"}
# Re-run with the reviewer's comments when a plan is sent back.
REVISABLE_SKILLS = frozenset({"system-architecture", "system-design", "task-planning"})

TEMPLATES: dict[str, list[StepSpec]] = {
    "discovery": [
        ("discover", "reverse-engineering", "Map the codebase, data model and contracts", []),
        ("architect", "system-architecture", "Produce target architecture + ADRs", ["discover"]),
    ],
    "feature": [
        ("discover", "reverse-engineering", "Map the impacted area of the codebase", []),
        ("research", "docs-research", "Ground APIs/versions for libraries in scope", ["discover"]),
        ("design", "system-design", "Low-level design aligned to acceptance criteria", ["discover", "research"]),
        ("plan", "task-planning", "Plan the change: approach, files, tests and risks", ["design"]),
        ("implement", "code-generation", "Implement the design incl. unit tests", ["design", "research", "plan"]),
        ("review", "clean-design-review", "SOLID/clean-architecture review + fixes", ["implement"]),
        ("test-plan", "test-strategy", "Derive test plan from acceptance criteria", ["design"]),
        ("e2e", "playwright-automation", "Generate E2E/API automation", ["implement", "test-plan"]),
        ("ship", "devsecops", "Security scan, CI updates, open PR", ["review", "e2e"]),
    ],
    "bugfix": [
        ("discover", "reverse-engineering", "Locate the defect and its blast radius", []),
        ("plan", "task-planning", "Plan the change: approach, files, tests and risks", ["discover"]),
        ("implement", "code-generation", "Fix root cause + regression test", ["discover", "plan"]),
        ("ship", "devsecops", "Scan and open PR", ["implement"]),
    ],
    "incident": [
        ("triage", "incident-triage", "Correlate errors/traces to code", []),
        ("discover", "reverse-engineering", "Inspect implicated code paths", ["triage"]),
        ("plan", "task-planning", "Plan the change: approach, files, tests and risks", ["triage", "discover"]),
        ("implement", "code-generation", "Fix + regression test from the stack trace", ["triage", "discover", "plan"]),
        ("ship", "devsecops", "Scan and open PR", ["implement"]),
    ],
    "tests": [
        ("discover", "reverse-engineering", "Map testable surface and contracts", []),
        ("test-plan", "test-strategy", "Risk-based test plan", ["discover"]),
        ("plan", "task-planning", "Plan the change: approach, files, tests and risks", ["test-plan"]),
        ("e2e", "playwright-automation", "Generate automation suites", ["test-plan", "plan"]),
    ],
    "review": [("review", "clean-design-review", "Review the change set", [])],
    "upgrade": [
        ("discover", "reverse-engineering", "Map manifests, versions in use and upgrade blast radius", []),
        ("research", "docs-research", "Find target versions and breaking changes", ["discover"]),
        ("plan", "task-planning", "Plan the change: approach, files, tests and risks", ["discover", "research"]),
        ("upgrade", "application-upgrade", "Upgrade in small verified increments", ["discover", "research", "plan"]),
        ("review", "clean-design-review", "Review the upgrade changes", ["upgrade"]),
        ("ship", "devsecops", "Scan and open PR", ["review"]),
    ],
    "document": [
        ("discover", "reverse-engineering", "Map the codebase with evidence", []),
        ("document", "documentation", "Write onboarding and architecture docs from evidence", ["discover"]),
    ],
    "performance": [
        ("discover", "reverse-engineering", "Map request paths, data access and external calls", []),
        ("analyze", "performance-analysis", "Locate likely hotspots and how to measure them", ["discover"]),
    ],
    "refactor": [
        ("discover", "reverse-engineering", "Map dependencies and hotspots", []),
        ("design", "system-design", "Target design + migration steps", ["discover"]),
        ("plan", "task-planning", "Plan the change: approach, files, tests and risks", ["design"]),
        ("implement", "code-generation", "Refactor behind passing tests", ["design", "plan"]),
        ("review", "clean-design-review", "Review", ["implement"]),
        ("ship", "devsecops", "Scan and open PR", ["review"]),
    ],
    "specify": [
        ("interview", "requirements-interview", "Agree the goal, constraints and success test", []),
        ("spec", "specification", "Write acceptance criteria and boundaries", ["interview"]),
        ("plan", "task-planning", "Break the spec into verifiable tasks", ["spec"]),
    ],
    "launch": [
        ("review", "code-review", "Five-axis review of the release change", []),
        ("security", "security-audit", "Threat model and weaknesses of the change", []),
        ("tests", "test-strategy", "Untested risks in the change", []),
        ("speed", "performance-analysis", "Likely performance risks in the change", []),
        (
            "decide",
            "shipping-launch",
            "Go or no-go with rollout and rollback",
            ["review", "security", "tests", "speed"],
        ),
    ],
}
TEMPLATES["migration"] = TEMPLATES["refactor"]


def task_inputs(state: RunState, goal: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    r = state.request
    task = {
        k: v
        for k, v in {
            "kind": r.kind,
            "title": r.title,
            "description": r.description,
            "jira_key": r.jira_key,
            "figma_url": r.figma_url,
            "sentry_issue": r.sentry_issue,
            "constraints": r.constraints,
        }.items()
        if v not in (None, [], "")
    }
    return {"task": task, "goal": goal, "params": params or {}}


def validate_plan(steps: list[PlanStep], registry: SkillRegistry, *, max_steps: int, kind: str) -> list[str]:
    errors: list[str] = []
    ids = [s.id for s in steps]
    if not steps:
        errors.append("plan is empty")
    if len(steps) > max_steps:
        errors.append(f"plan has {len(steps)} steps (max {max_steps})")
    if len(ids) != len(set(ids)):
        errors.append("duplicate step ids")
    known = {s.id for s in registry.all()}
    for s in steps:
        if s.skill not in known:
            errors.append(f"step '{s.id}': unknown skill '{s.skill}'")
            continue
        missing = [d for d in s.depends_on if d not in ids]
        if missing:
            errors.append(f"step '{s.id}': unknown dependencies {missing}")
        bad = list(registry.validator(registry.get(s.skill).input_schema).iter_errors(s.inputs))
        if bad:
            errors.append(f"step '{s.id}': invalid inputs: {bad[0].message}")
    # cycle detection (Kahn)
    indeg = {s.id: 0 for s in steps}
    for s in steps:
        for d in s.depends_on:
            if d in indeg:
                indeg[s.id] += 1
    q = deque(i for i, n in indeg.items() if n == 0)
    order: list[str] = []
    while q:
        cur = q.popleft()
        order.append(cur)
        for s in steps:
            if cur in s.depends_on:
                indeg[s.id] -= 1
                if indeg[s.id] == 0:
                    q.append(s.id)
    if len(order) != len(steps):
        errors.append("plan contains a dependency cycle")
    # the ordering rules walk the graph, so they only run once it is sound
    return errors or _ordering_errors(steps, order, registry, kind)


def _ordering_errors(steps: list[PlanStep], order: list[str], registry: SkillRegistry, kind: str) -> list[str]:
    """Discovery comes before any code change, and devsecops comes after everything."""
    by_id = {s.id: s for s in steps}
    upstream: dict[str, set[str]] = {}  # step id -> every step it depends on, directly or not
    for sid in order:
        upstream[sid] = set()
        for d in by_id[sid].depends_on:
            upstream[sid] |= {d} | upstream[d]

    errors: list[str] = []
    if kind != "review":
        discovery = {DISCOVERY_SKILL} | ({"incident-triage"} if kind == "incident" else set())
        for s in steps:
            if not registry.get(s.skill).writes_code or s.skill in DOCUMENT_ONLY_SKILLS:
                continue
            if not discovery & {by_id[d].skill for d in upstream[s.id]}:
                errors.append(f"step '{s.id}': changes code, so it must depend on {' or '.join(sorted(discovery))}")

    ships = [s.id for s in steps if s.skill == SHIP_SKILL]
    if len(ships) > 1:
        errors.append(f"only one {SHIP_SKILL} step is allowed, found {ships}")
    elif ships and (missed := sorted(set(by_id) - upstream[ships[0]] - set(ships))):
        errors.append(f"step '{ships[0]}': {SHIP_SKILL} must be last, but it does not depend on {missed}")
    return errors


class Planner(Protocol):
    async def plan(self, state: RunState, registry: SkillRegistry) -> tuple[list[PlanStep], str]: ...


class TemplatePlanner:
    def __init__(self, templates: dict[str, list[StepSpec]] | None = None) -> None:
        self.templates = templates or TEMPLATES

    async def plan(self, state: RunState, registry: SkillRegistry) -> tuple[list[PlanStep], str]:
        spec = self.templates.get(state.request.kind) or self.templates["discovery"]
        has_ui = bool(state.stack and any(f.category == "ui" for c in state.stack.components for f in c.frameworks))
        steps = []
        for sid, skill, goal, deps in spec:
            if skill == "playwright-automation" and not has_ui and not state.request.figma_url:
                params: dict[str, Any] = {"mode": "api"}
            elif skill == "playwright-automation":
                params = {"mode": "ui"}
            elif skill == "code-generation" and state.request.figma_url:
                params = {"mode": "fullstack" if has_ui else "ui", "figma_url": state.request.figma_url}
            else:
                params = {}
            steps.append(
                PlanStep(id=sid, skill=skill, goal=goal, depends_on=deps, inputs=task_inputs(state, goal, params))
            )
        return steps, f"template:{state.request.kind}"


class LLMPlanner:
    def __init__(
        self,
        llm: LLMProvider,
        prompt_path: Path,
        *,
        max_steps: int = 24,
        attempts: int = 3,
        fallback: Planner | None = None,
    ) -> None:
        self.llm, self.prompt, self.max_steps, self.attempts = llm, prompt_path.read_text("utf-8"), max_steps, attempts
        self.fallback = fallback or TemplatePlanner()

    async def plan(self, state: RunState, registry: SkillRegistry) -> tuple[list[PlanStep], str]:
        submit = ToolSpec(name="submit_plan", description="Submit the execution plan.", input_schema=PLAN_SCHEMA)
        system = self.prompt + "\n\n# Available skills\n" + registry.catalog_for_planner()
        user = {"request": state.request.model_dump(), "stack": state.stack.summary() if state.stack else None}
        messages: list[dict[str, Any]] = [
            {"role": "user", "content": [{"type": "text", "text": json.dumps(user, default=str)}]}
        ]
        for _attempt in range(self.attempts):
            try:
                resp = await self.llm.complete(
                    system=system, messages=messages, tools=[submit], tier="planner", tag="orchestrator"
                )
            except FactoryError as exc:
                log.warning("planner_llm_failed", error=exc.to_dict())
                break
            messages.append(resp.assistant_message())
            call = next((c for c in resp.tool_calls if c.name == "submit_plan"), None)
            if call is None:
                messages.append({"role": "user", "content": [{"type": "text", "text": "Call submit_plan."}]})
                continue
            steps = [
                PlanStep(
                    id=s["id"],
                    skill=s["skill"],
                    goal=s["goal"],
                    depends_on=s.get("depends_on", []),
                    inputs=task_inputs(state, s["goal"], s.get("params")),
                )
                for s in call.arguments["steps"]
            ]
            errors = validate_plan(steps, registry, max_steps=self.max_steps, kind=state.request.kind)
            if not errors:
                return steps, call.arguments.get("rationale", "")
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": call.id, "is_error": True, "content": "\n".join(errors)}
                    ],
                }
            )
        log.warning("planner_fallback_to_template")
        return await self.fallback.plan(state, registry)


PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["rationale", "steps"],
    "properties": {
        "rationale": {"type": "string", "maxLength": 2000},
        "risks": {"type": "array", "items": {"type": "string"}},
        "steps": {
            "type": "array",
            "minItems": 1,
            "maxItems": 24,
            "items": {
                "type": "object",
                "required": ["id", "skill", "goal"],
                "properties": {
                    "id": {"type": "string", "pattern": "^[a-z0-9][a-z0-9-]{0,40}$"},
                    "skill": {"type": "string"},
                    "goal": {"type": "string", "maxLength": 500},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "params": {"type": "object"},
                },
                "additionalProperties": False,
            },
        },
    },
    "additionalProperties": False,
}


def ensure_valid(steps: list[PlanStep], registry: SkillRegistry, max_steps: int, kind: str) -> None:
    errors = validate_plan(steps, registry, max_steps=max_steps, kind=kind)
    if errors:
        raise PlanInvalidError("; ".join(errors))
