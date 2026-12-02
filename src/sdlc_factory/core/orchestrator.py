"""The Orchestrator: plan -> execute -> verify -> refine, over a durable DAG of skill steps.

Run lifecycle
  1. Isolate   : per-run git worktree on branch ``factory/<run_id>``
  2. Detect    : StackDetector -> StackProfile (low confidence => AWAITING_HUMAN, no guessing)
  3. Conventions: resolve a ConventionPack per component
  4. Plan      : Planner -> validated DAG (persisted)
  5. Execute   : ready steps in waves - read-only skills in parallel, code-writing skills serialized
                 (one worktree); each code step: checkpoint -> skill -> verify -> refine (bounded)
                 -> success checkpoint, or rollback to the pre-step checkpoint
  6. Handoffs  : skills may request follow-up skills (manifest allow-list + global step cap)
  7. Persist   : every transition saved with CAS => any replica can resume the run
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sdlc_factory.core.errors import FactoryError, HandoffRejectedError
from sdlc_factory.core.planner import Planner, ensure_valid, task_inputs
from sdlc_factory.core.state import (
    TERMINAL_STEP,
    Attempt,
    PlanStep,
    RunState,
    RunStatus,
    StepStatus,
    WorkRequest,
)
from sdlc_factory.guardrails.hallucination import evidence_findings
from sdlc_factory.guardrails.rollback import GitWorkspace
from sdlc_factory.guardrails.verification import Verifier
from sdlc_factory.llm.provider import LLMProvider
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway, ToolRouter
from sdlc_factory.mcp.policy import Environment, PolicyDoc, PolicyEngine, PolicyRule
from sdlc_factory.mcp.workspace_server import build_workspace_server
from sdlc_factory.observability.logging import bound_context, get_logger
from sdlc_factory.observability.tracing import get_metrics, tracer
from sdlc_factory.persistence.store import StateStore
from sdlc_factory.skills.registry import SkillManifest, SkillRegistry
from sdlc_factory.skills.runtime import SkillInvocation, SkillResult, SkillRunner
from sdlc_factory.stack.conventions import ConventionPack, ConventionRegistry
from sdlc_factory.stack.detector import Component, StackDetector

log = get_logger(__name__)


@dataclass(slots=True)
class OrchestratorSettings:
    worktrees_dir: Path = field(default_factory=lambda: Path(".factory/worktrees"))
    max_parallel_steps: int = 4
    max_steps: int = 24
    min_stack_confidence: float = 0.5
    fail_fast: bool = True


def workspace_policy(environment: Environment) -> PolicyEngine:
    """Local worktree edits are reversible -> auto-approved outside production."""
    doc = PolicyDoc(
        environment=environment,
        servers={},
        rules=[  # type: ignore[arg-type]
            PolicyRule(id="ws-read", server="workspace", tool="list_files", level="read"),
            PolicyRule(id="ws-read2", server="workspace", tool="read_file", level="read"),
            PolicyRule(id="ws-read3", server="workspace", tool="search_text", level="read"),
            PolicyRule(
                id="ws-write",
                server="workspace",
                tool="*",
                level="write",
                auto_approve_in=["sandbox", "dev", "staging"],
            ),
        ],
    )
    return PolicyEngine(doc)


class Orchestrator:
    def __init__(
        self,
        *,
        registry: SkillRegistry,
        planner: Planner,
        llm: LLMProvider,
        store: StateStore,
        shared_gateway: MCPGateway,
        conventions: ConventionRegistry,
        detector: StackDetector | None = None,
        verifier: Verifier | None = None,
        settings: OrchestratorSettings | None = None,
    ) -> None:
        self.registry, self.planner, self.llm, self.store = registry, planner, llm, store
        self.shared = shared_gateway
        self.conventions = conventions
        self.detector = detector or StackDetector()
        self.verifier = verifier or Verifier()
        self.settings = settings or OrchestratorSettings()
        self._persist_lock = asyncio.Lock()
        self._metrics = get_metrics()

    # ---- public API ----------------------------------------------------------------------------
    async def start(self, request: WorkRequest) -> RunState:
        state = await self.store.save(RunState(request=request))
        return await self.resume(state.run_id)

    async def resume(self, run_id: str) -> RunState:
        state = await self.store.load(run_id)
        if state is None:
            raise FactoryError(f"unknown run {run_id}")
        with bound_context(run_id=run_id), tracer().start_as_current_span("run", attributes={"factory.run": run_id}):
            try:
                return await self._drive(state)
            except FactoryError as exc:
                log.error("run_failed", error=exc.to_dict())
                state.status = RunStatus.FAILED
                state.errors.append(exc.to_dict())
                await self._persist(state)
                return state

    # ---- driver --------------------------------------------------------------------------------
    async def _drive(self, state: RunState) -> RunState:
        if state.status in {RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED}:
            return state
        state.status = RunStatus.RUNNING
        ws = await GitWorkspace.open_or_create(
            Path(state.request.repo_path), state.run_id, state.request.base_ref, self.settings.worktrees_dir
        )
        state.workspace, state.branch = str(ws.path), ws.branch
        await self._persist(state)

        if state.stack is None:
            state.stack = self.detector.detect(ws.path)
            log.info("stack_detected", summary=state.stack.summary())
            if state.stack.confidence < self.settings.min_stack_confidence:
                state.status = RunStatus.AWAITING_HUMAN
                state.errors.append(
                    {
                        "code": "LOW_STACK_CONFIDENCE",
                        "confidence": state.stack.confidence,
                        "message": "confirm the stack (e.g. add a manifest or a .factory.yaml hint)",
                    }
                )
                await self._persist(state)
                return state
            await self._persist(state)

        targets = [(c, self.conventions.resolve(c)) for c in state.stack.components] or [
            (
                Component(path="", ecosystem="unknown", language=state.stack.primary_language or "unknown"),
                self.conventions.resolve(Component(path="", ecosystem="unknown", language="unknown")),
            )
        ]

        if not state.plan:
            steps, rationale = await self.planner.plan(state, self.registry)
            ensure_valid(steps, self.registry, self.settings.max_steps)
            state.plan, state.plan_rationale = steps, rationale
            log.info("plan_created", steps=[f"{s.id}:{s.skill}" for s in steps], rationale=rationale)
            await self._persist(state)

        changed: set[str] = set()
        local = MCPGateway(
            MCPConfig(servers={}),
            workspace_policy(state.request.environment),
            local_servers={"workspace": build_workspace_server(ws.path, changed=changed)},
        )
        async with local:
            runner = SkillRunner(self.llm, self.registry, ToolRouter(local, self.shared))
            await self._execute_dag(state, ws, runner, targets, changed)

        failed = [s for s in state.plan if s.status is StepStatus.FAILED]
        state.status = RunStatus.FAILED if failed else RunStatus.SUCCEEDED
        with contextlib.suppress(FactoryError):
            state.artifacts["diff_stat"] = await ws.diff_stat()
        await self._persist(state)
        log.info("run_finished", status=state.status, failed=[s.id for s in failed])
        return state

    async def _execute_dag(
        self,
        state: RunState,
        ws: GitWorkspace,
        runner: SkillRunner,
        targets: list[tuple[Component, ConventionPack]],
        changed: set[str],
    ) -> None:
        sem = asyncio.Semaphore(self.settings.max_parallel_steps)
        while True:
            if self.settings.fail_fast and any(s.status is StepStatus.FAILED for s in state.plan):
                break
            ready = state.ready_steps()
            if not ready:
                break
            readers = [s for s in ready if not self.registry.get(s.skill).writes_code]
            writers = [s for s in ready if self.registry.get(s.skill).writes_code]
            wave = readers or writers[:1]  # one writer at a time: the worktree is shared

            async def run(step: PlanStep) -> None:
                async with sem:
                    await self._run_step(state, step, ws, runner, targets, changed)

            async with asyncio.TaskGroup() as tg:
                for step in wave:
                    tg.create_task(run(step))

        for s in state.plan:  # anything left un-runnable is skipped, with the reason recorded
            if s.status is StepStatus.PENDING:
                s.status = StepStatus.SKIPPED
        await self._persist(state)

    # ---- one step: plan -> execute -> verify -> refine ------------------------------------------
    async def _run_step(
        self,
        state: RunState,
        step: PlanStep,
        ws: GitWorkspace,
        runner: SkillRunner,
        targets: list[tuple[Component, ConventionPack]],
        changed: set[str],
    ) -> None:
        skill = self.registry.get(step.skill)
        with (
            bound_context(step_id=step.id, skill=skill.id),
            tracer().start_as_current_span(f"step {step.id}", attributes={"factory.skill": skill.id}),
        ):
            step.status = StepStatus.RUNNING
            await self._persist(state)
            pre_step = await ws.checkpoint(f"{step.id} start") if skill.writes_code else None
            feedback: list[str] = []
            max_attempts = (skill.budget.max_refinements + 1) if skill.writes_code else 2

            for n in range(1, max_attempts + 1):
                attempt = Attempt(n=n, checkpoint=pre_step)
                step.attempts.append(attempt)
                if skill.writes_code:
                    changed.clear()
                inv = SkillInvocation(
                    run_id=state.run_id,
                    step_id=step.id,
                    skill=skill,
                    inputs=step.inputs,
                    stack_summary=state.stack.summary() if state.stack else "unknown",
                    conventions="\n\n".join(p.prompt_block() for _, p in targets),
                    upstream=state.outputs_for(step),
                    feedback=feedback,
                )
                try:
                    result = await runner.run(inv)
                except FactoryError as exc:
                    attempt.outcome, attempt.error = "error", exc.to_dict()
                    log.warning("step_attempt_error", attempt=n, error=exc.to_dict())
                    if not exc.retryable:
                        break
                    feedback.append(f"{exc.code}: {exc.message}")
                    continue

                if not skill.writes_code and "evidence_exists" in skill.verification:
                    bogus = evidence_findings(result.output, ws.path)
                    if bogus:
                        attempt.outcome = "verification_failed"
                        attempt.verification = {"passed": False, "evidence": bogus}
                        feedback.append("Evidence references that do not exist:\n" + "\n".join(bogus[:20]))
                        continue

                if skill.writes_code:
                    actual = await ws.changed_files(pre_step) if pre_step else set(changed)
                    report = await self.verifier.verify(ws.path, targets, actual, result.output, result.ledger)
                    attempt.verification = report.model_dump()
                    if not report.passed:
                        attempt.outcome = "verification_failed"
                        self._metrics.refinements.add(1, {"skill": skill.id})
                        if report.infra_error:
                            attempt.error = {"code": "TOOLCHAIN_MISSING", "message": report.feedback()}
                            break
                        feedback.append(report.feedback())
                        await self._persist(state)
                        continue
                    attempt.checkpoint = await ws.checkpoint(f"{step.id} verified (attempt {n})")

                attempt.outcome = "succeeded"
                await self._succeed(state, step, skill, result)
                return

            # exhausted: roll back so downstream/other steps start from a clean, verified tree
            if pre_step:
                await ws.rollback(pre_step)
            step.status = StepStatus.FAILED
            self._metrics.step_outcomes.add(1, {"skill": skill.id, "outcome": "failed"})
            state.errors.append({"step": step.id, "code": "STEP_FAILED", "attempts": len(step.attempts)})
            await self._persist(state)

    async def _succeed(self, state: RunState, step: PlanStep, skill: SkillManifest, result: SkillResult) -> None:
        step.output = result.output
        step.status = StepStatus.SUCCEEDED
        self._metrics.step_outcomes.add(1, {"skill": skill.id, "outcome": "succeeded"})
        if result.denied_calls:
            state.artifacts.setdefault("denied_calls", []).extend(result.denied_calls)
        for h in result.output.get("handoffs", []) or []:
            try:
                self._add_handoff(state, step, skill, h)
            except HandoffRejectedError as exc:
                log.warning("handoff_rejected", error=exc.to_dict())
        await self._persist(state)

    def _add_handoff(self, state: RunState, step: PlanStep, skill: SkillManifest, h: dict[str, Any]) -> None:
        target = str(h.get("to", ""))
        if not skill.can_handoff_to(target):
            raise HandoffRejectedError(f"{skill.id} may not hand off to '{target}'")
        if len(state.plan) >= self.settings.max_steps:
            raise HandoffRejectedError("global step cap reached")
        new_id = f"{step.id}-to-{target}"[:40]
        if any(s.id == new_id for s in state.plan):
            return  # idempotent on resume
        goal = str(h.get("reason", f"handoff from {step.id}"))[:500]
        state.plan.append(
            PlanStep(
                id=new_id,
                skill=target,
                goal=goal,
                depends_on=[step.id],
                spawned_by=step.id,
                inputs=task_inputs(state, goal, h.get("params") or {}),
            )
        )
        log.info("handoff_added", from_step=step.id, to=target)

    async def _persist(self, state: RunState) -> None:
        async with self._persist_lock:
            saved = await self.store.save(state)
            state.version = saved.version
            state.updated_at = saved.updated_at

    @staticmethod
    def is_terminal(step: PlanStep) -> bool:
        return step.status in TERMINAL_STEP
