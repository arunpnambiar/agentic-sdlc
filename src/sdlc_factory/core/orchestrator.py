"""The Orchestrator: plan -> execute -> verify -> refine, over a durable DAG of skill steps.

Run lifecycle
  1. Isolate   : per-run git worktree on branch ``factory/<run_id>``
  2. Detect    : StackDetector -> StackProfile (low confidence => AWAITING_HUMAN, no guessing)
  3. Conventions: resolve a ConventionPack per component
  4. Plan      : Planner -> validated DAG (persisted). If the repository has no current baseline in
                 docs/baseline/, a step that writes it is put right after discovery
  5. Execute   : ready steps in waves - read-only skills in parallel, code-writing skills serialized
                 (one worktree); each code step: checkpoint -> skill -> verify -> refine (bounded)
                 -> success checkpoint, or rollback to the pre-step checkpoint. Every step also runs
                 its playbook's proof checks; more than two failures on the first pass stops the step
                 as a process fault (fix the playbook, not the output)
  6. Approve   : no step changes code until a person approves it. Read-only and document-only steps run
                 first, then the run waits (AWAITING_HUMAN) to be approved or sent back with comments
  7. Handoffs  : skills may request follow-up skills (manifest allow-list + global step cap)
  8. Persist   : every transition saved with CAS => any replica can resume the run
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sdlc_factory.core.baseline import BASELINE_SKILL, add_baseline, baseline_params, stamp_index
from sdlc_factory.core.errors import FactoryError, HandoffRejectedError
from sdlc_factory.core.planner import (
    NO_APPROVAL_SKILLS,
    REVISABLE_SKILLS,
    SHIP_SKILL,
    Planner,
    ensure_valid,
    task_inputs,
    validate_plan,
)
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
from sdlc_factory.guardrails.proof import ProofContext, ProofReport, run_proof
from sdlc_factory.guardrails.rollback import GitWorkspace, rev_parse
from sdlc_factory.guardrails.verification import Verifier, is_document
from sdlc_factory.llm.provider import LLMProvider
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway, ToolRouter
from sdlc_factory.mcp.policy import Environment, PolicyDoc, PolicyEngine, PolicyRule
from sdlc_factory.mcp.workspace_server import build_workspace_server
from sdlc_factory.observability.logging import bound_context, get_logger
from sdlc_factory.observability.tracing import get_metrics, tracer
from sdlc_factory.persistence.store import StateStore
from sdlc_factory.skills.registry import SkillManifest, SkillRegistry
from sdlc_factory.skills.runtime import EvidenceLedger, SkillInvocation, SkillResult, SkillRunner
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
    require_plan_approval: bool = True
    require_baseline: bool = True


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

    async def approve_plan(self, run_id: str) -> RunState:
        """Allow the code steps the person was shown, then carry on."""
        state = await self._load_waiting(run_id)
        if await rev_parse(Path(state.request.repo_path), state.request.base_ref) != state.base_commit:
            raise FactoryError("the repository has moved since this plan was made: start a new run")
        state.approved_steps += state.artifacts.pop("awaiting_approval")
        await self._persist(state)
        return await self.resume(run_id)

    async def revise_plan(self, run_id: str, feedback: str) -> RunState:
        """Re-run the design and planning steps with the reviewer's comments, then wait again."""
        state = await self._load_waiting(run_id)
        redo = {s.id for s in state.plan if s.skill in REVISABLE_SKILLS and s.status is StepStatus.SUCCEEDED}
        if not redo:
            raise FactoryError("this plan has no design or planning step: start a new run with a fuller description")
        safe = [s for s in state.plan if s.status is StepStatus.SUCCEEDED and not self._changes_code(s)]
        while more := {s.id for s in safe if redo & set(s.depends_on)} - redo:
            redo |= more
        for s in state.plan:
            if s.id in redo:
                s.status, s.output = StepStatus.PENDING, None
        done = {s.id for s in state.plan if s.status is StepStatus.SUCCEEDED}
        state.approved_steps = [i for i in state.approved_steps if i in done]
        state.plan_feedback.append(feedback)
        state.artifacts.pop("awaiting_approval")
        await self._persist(state)
        return await self.resume(run_id)

    async def _load_waiting(self, run_id: str) -> RunState:
        state = await self.store.load(run_id)
        if state is None:
            raise FactoryError(f"unknown run {run_id}")
        if state.status is not RunStatus.AWAITING_HUMAN or not state.artifacts.get("awaiting_approval"):
            raise FactoryError(f"run {run_id} is not waiting for a plan to be approved")
        return state

    def _changes_code(self, step: PlanStep) -> bool:
        return self.registry.get(step.skill).writes_code and step.skill not in NO_APPROVAL_SKILLS

    def _needs_approval(self, state: RunState, step: PlanStep) -> bool:
        if not self.settings.require_plan_approval or step.id in state.approved_steps:
            return False
        return self._changes_code(step)

    def _waiting_for_approval(self, state: RunState) -> list[str]:
        """Every unapproved code step, once nothing else is able to run."""
        if any(s.status is StepStatus.FAILED for s in state.plan):
            return []
        if not any(self._needs_approval(state, s) for s in state.ready_steps()):
            return []
        return [s.id for s in state.plan if s.status is StepStatus.PENDING and self._needs_approval(state, s)]

    # ---- driver --------------------------------------------------------------------------------
    async def _drive(self, state: RunState) -> RunState:
        if state.status in {RunStatus.SUCCEEDED, RunStatus.FAILED, RunStatus.CANCELLED}:
            return state
        state.status = RunStatus.RUNNING
        ws = await GitWorkspace.open_or_create(
            Path(state.request.repo_path), state.run_id, state.request.base_ref, self.settings.worktrees_dir
        )
        state.workspace, state.branch = str(ws.path), ws.branch
        state.base_commit = state.base_commit or ws.base_sha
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
            ensure_valid(steps, self.registry, self.settings.max_steps, state.request.kind)
            wanted = self.settings.require_baseline and all(s.skill != BASELINE_SKILL for s in steps)
            if wanted and (params := await baseline_params(ws)) is not None:
                steps = add_baseline(steps, state, params)
                ensure_valid(steps, self.registry, self.settings.max_steps, state.request.kind)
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
        waiting = self._waiting_for_approval(state)
        if waiting:
            state.status = RunStatus.AWAITING_HUMAN
            state.artifacts["awaiting_approval"] = waiting
        else:
            state.status = RunStatus.FAILED if failed else RunStatus.SUCCEEDED
            state.artifacts.pop("awaiting_approval", None)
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
            ready = [s for s in state.ready_steps() if not self._needs_approval(state, s)]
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

        waiting = self._waiting_for_approval(state)
        for s in state.plan:  # anything left un-runnable is skipped, with the reason recorded
            if s.status is StepStatus.PENDING and not waiting:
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
            ledger = EvidenceLedger()
            written: set[str] = set()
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
                    revisions=state.plan_feedback if skill.id in REVISABLE_SKILLS else [],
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

                ledger.merge(result.ledger)
                problems: list[str] = []
                verification: dict[str, Any] = {}
                actual: set[str] = set()
                this_attempt: set[str] = set()
                if skill.writes_code:
                    this_attempt = {p.replace("\\", "/") for p in changed}
                    written |= this_attempt
                    actual = await ws.changed_files(pre_step) if pre_step else set(this_attempt)
                    report = await self.verifier.verify(ws.path, targets, actual, result.output, result.ledger)
                    verification = report.model_dump()
                    if report.infra_error:
                        attempt.outcome, attempt.verification = "verification_failed", verification
                        attempt.error = {"code": "TOOLCHAIN_MISSING", "message": report.feedback()}
                        break
                    if not report.passed:
                        problems.append(report.feedback())
                    # Only skills exempt from approval get here unapproved: make sure they earned it.
                    unapproved = self.settings.require_plan_approval and step.id not in state.approved_steps
                    if unapproved and (code := sorted(f for f in actual if not is_document(f))):
                        listed = "\n".join(code[:20])
                        problems.append(f"Before the plan is approved only documents may change, not:\n{listed}")
                elif "evidence_exists" in skill.verification:
                    bogus = evidence_findings(result.output, ws.path)
                    verification = {"passed": not bogus, "evidence": bogus}
                    if bogus:
                        problems.append("Evidence references that do not exist:\n" + "\n".join(bogus[:20]))

                added = await ws.added_text(pre_step, actual & written) if pre_step else {}
                proof = self._prove(skill, step, state, ws.path, result, ledger, actual, this_attempt, added)
                if proof is not None:
                    verification["proof"] = proof.model_dump()
                    log.info("proof", passed=proof.passed, lines=proof.lines())
                    if not proof.passed:
                        problems.append(proof.feedback())
                attempt.verification = verification or None

                if problems:
                    attempt.outcome = "verification_failed"
                    self._metrics.refinements.add(1, {"skill": skill.id})
                    # More than two failed checks on the first pass: the process is at fault, so stop.
                    if n == 1 and proof is not None and len(proof.failures) > 2:
                        attempt.outcome = "process_fault"
                        attempt.error = {"code": "PROCESS_FAULT", "message": proof.diagnosis()}
                        break
                    feedback.append("\n\n".join(problems))
                    await self._persist(state)
                    continue

                if skill.id == BASELINE_SKILL and state.base_commit:
                    pending = [str(p) for p in result.output.get("pending_modules", [])]
                    stamp_index(ws.path, state.base_commit, pending)
                if skill.writes_code:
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

    def _prove(
        self,
        skill: SkillManifest,
        step: PlanStep,
        state: RunState,
        root: Path,
        result: SkillResult,
        ledger: EvidenceLedger,
        changed: set[str],
        written: set[str],
        added: dict[str, str],
    ) -> ProofReport | None:
        if skill.playbook is None:
            return None
        context = ProofContext(
            root=root,
            output=result.output,
            ledger=ledger,
            inputs=step.inputs,
            upstream=state.outputs_for(step),
            changed=changed,
            written=written,
            added=added,
            tools_offered=result.tools_offered,
            allowed_handoffs={h.to for h in skill.handoffs},
        )
        return run_proof(skill.playbook.proof, context)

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
        missing = set(self.registry.get(target).required_servers) - set(self.shared.server_names)
        if missing:  # a follow-up that cannot work would fail the whole run
            raise HandoffRejectedError(f"'{target}' needs unconnected MCP servers: {sorted(missing)}")
        new_id = f"{step.id}-to-{target}"[:40]
        if any(s.id == new_id for s in state.plan):
            return  # idempotent on resume
        goal = str(h.get("reason", f"handoff from {step.id}"))[:500]
        new = PlanStep(
            id=new_id,
            skill=target,
            goal=goal,
            depends_on=[step.id],
            spawned_by=step.id,
            inputs=task_inputs(state, goal, h.get("params") or {}),
        )
        # A follow-up must obey the same ordering rules as the plan: devsecops stays last.
        ship = next((s for s in state.plan if s.skill == SHIP_SKILL), None)
        candidate = [*state.plan, new]
        if target == SHIP_SKILL:
            new.depends_on = [s.id for s in state.plan]
        elif ship is not None:
            if ship.status is not StepStatus.PENDING:
                raise HandoffRejectedError(f"'{target}' cannot be added after {SHIP_SKILL} has started")
            waits = ship.model_copy(update={"depends_on": [*ship.depends_on, new_id]})
            candidate = [waits if s is ship else s for s in candidate]
        errors = validate_plan(candidate, self.registry, max_steps=self.settings.max_steps, kind=state.request.kind)
        if errors:
            raise HandoffRejectedError("; ".join(errors))
        if ship is not None and target != SHIP_SKILL:
            ship.depends_on = [*ship.depends_on, new_id]
        state.plan.append(new)
        log.info("handoff_added", from_step=step.id, to=target)

    async def _persist(self, state: RunState) -> None:
        async with self._persist_lock:
            saved = await self.store.save(state)
            state.version = saved.version
            state.updated_at = saved.updated_at

    @staticmethod
    def is_terminal(step: PlanStep) -> bool:
        return step.status in TERMINAL_STEP
