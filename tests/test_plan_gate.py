"""Plan first: baseline documents on first use, and no code change before a person approves."""

from __future__ import annotations

from pathlib import Path

import pytest

from conftest import git_init, write
from sdlc_factory.core.baseline import BASELINE_SKILL, add_baseline, baseline_params, stamp_index
from sdlc_factory.core.errors import FactoryError
from sdlc_factory.core.orchestrator import Orchestrator
from sdlc_factory.core.plan_report import render_plan
from sdlc_factory.core.planner import TEMPLATES, TemplatePlanner, ensure_valid, task_inputs
from sdlc_factory.core.state import PlanStep, RunState, RunStatus, StepStatus, WorkRequest
from sdlc_factory.guardrails.proof import ProofContext, run_proof
from sdlc_factory.guardrails.rollback import GitWorkspace, rev_parse
from sdlc_factory.llm.provider import ScriptedProvider
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway
from sdlc_factory.mcp.policy import PolicyDoc, PolicyEngine
from sdlc_factory.persistence.store import SQLiteStateStore
from sdlc_factory.skills.playbook import Proof, ProofCheck
from sdlc_factory.skills.runtime import EvidenceLedger


def template_plan(kind: str) -> tuple[RunState, list[PlanStep]]:
    state = RunState(request=WorkRequest(kind=kind, title="t", repo_path="."))
    steps = [
        PlanStep(id=i, skill=s, goal=g, depends_on=d, inputs=task_inputs(state, g)) for i, s, g, d in TEMPLATES[kind]
    ]
    return state, steps


@pytest.mark.parametrize("kind", sorted(TEMPLATES))
def test_every_template_stays_valid_with_a_baseline(kind: str, registry) -> None:
    state, steps = template_plan(kind)
    steps = add_baseline(steps, state, {"commit": "abc1234"})
    ensure_valid(steps, registry, 24, kind)
    assert [s.skill for s in steps].count(BASELINE_SKILL) == 1


def gate(tmp_path: Path, registry, conventions) -> tuple[Orchestrator, SQLiteStateStore]:
    store = SQLiteStateStore(tmp_path / "factory.db")
    orch = Orchestrator(
        registry=registry,
        planner=TemplatePlanner(),
        llm=ScriptedProvider({}),
        store=store,
        shared_gateway=MCPGateway(MCPConfig(servers={}), PolicyEngine(PolicyDoc(rules=[]))),
        conventions=conventions,
    )
    return orch, store


def bugfix_ready_to_implement(orch: Orchestrator) -> RunState:
    state, state.plan = template_plan("bugfix")
    for step_id in ("discover", "plan"):
        state.step(step_id).status = StepStatus.SUCCEEDED
        state.step(step_id).output = {"summary": f"{step_id} done"}
    return state


def test_code_steps_wait_until_approved(tmp_path: Path, registry, conventions) -> None:
    orch, _ = gate(tmp_path, registry, conventions)
    state = bugfix_ready_to_implement(orch)
    assert orch._waiting_for_approval(state) == ["implement", "ship"]
    state.approved_steps = ["implement", "ship"]
    assert orch._waiting_for_approval(state) == []


def test_document_steps_run_without_approval(tmp_path: Path, registry, conventions) -> None:
    orch, _ = gate(tmp_path, registry, conventions)
    state, state.plan = template_plan("bugfix")
    state.step("discover").status = StepStatus.SUCCEEDED
    assert orch._waiting_for_approval(state) == []  # the planning step is next, and it only writes documents


def test_code_step_added_after_approval_asks_again(tmp_path: Path, registry, conventions) -> None:
    orch, _ = gate(tmp_path, registry, conventions)
    state = bugfix_ready_to_implement(orch)
    state.approved_steps = ["implement", "ship"]
    state.step("implement").status = StepStatus.SUCCEEDED
    orch._add_handoff(state, state.step("implement"), registry.get("code-generation"), {"to": "observability"})
    assert orch._waiting_for_approval(state) == ["implement-to-observability"]


def test_the_plan_names_what_needs_approval(tmp_path: Path, registry, conventions) -> None:
    orch, _ = gate(tmp_path, registry, conventions)
    state = bugfix_ready_to_implement(orch)
    state.artifacts["awaiting_approval"] = orch._waiting_for_approval(state)
    text = render_plan(state)
    assert "needs approval" in text and "plan done" in text and f"sdlc-factory go {state.run_id}" in text


async def waiting_run(orch: Orchestrator, store: SQLiteStateStore, repo: Path) -> RunState:
    state = bugfix_ready_to_implement(orch)
    state.request.repo_path = str(repo)
    state.status = RunStatus.AWAITING_HUMAN
    state.base_commit = await rev_parse(repo, "HEAD")
    state.artifacts["awaiting_approval"] = ["implement", "ship"]
    return await store.save(state)


async def test_approval_is_refused_once_the_repository_moved(tmp_path: Path, registry, conventions) -> None:
    repo = git_init(write(tmp_path / "repo", {"a.py": "x = 1\n"}))
    orch, store = gate(tmp_path, registry, conventions)
    state = await waiting_run(orch, store, repo)
    state.base_commit = "0" * 40
    await store.save(state)
    with pytest.raises(FactoryError, match="moved"):
        await orch.approve_plan(state.run_id)


async def test_revise_resets_planning_steps_only(tmp_path: Path, registry, conventions, monkeypatch) -> None:
    repo = git_init(write(tmp_path / "repo", {"a.py": "x = 1\n"}))
    orch, store = gate(tmp_path, registry, conventions)
    state = await waiting_run(orch, store, repo)

    async def reload(run_id: str) -> RunState:
        loaded = await store.load(run_id)
        assert loaded is not None
        return loaded

    monkeypatch.setattr(orch, "resume", reload)
    revised = await orch.revise_plan(state.run_id, "cover the empty basket")
    assert revised.step("plan").status is StepStatus.PENDING
    assert revised.step("discover").status is StepStatus.SUCCEEDED
    assert revised.plan_feedback == ["cover the empty basket"] and not revised.approved_steps


async def test_baseline_is_written_once_and_updated_when_code_changes(tmp_path: Path) -> None:
    repo = git_init(write(tmp_path / "repo", {"a.py": "x = 1\n"}))
    ws = await GitWorkspace.open_or_create(repo, "r1", "HEAD", tmp_path / "wt")
    first = await baseline_params(ws)
    assert first == {"commit": ws.base_sha}

    write(ws.path, {"docs/baseline/README.md": "# Baseline\n"})
    stamp_index(ws.path, ws.base_sha, [])
    assert await baseline_params(ws) is None  # current: only the documents differ

    write(ws.path, {"a.py": "x = 2\n"})
    update = await baseline_params(ws)
    assert update is not None and update["changed_files"] == ["a.py"] and update["since_commit"] == ws.base_sha


async def test_pending_modules_bring_the_baseline_back(tmp_path: Path) -> None:
    repo = git_init(write(tmp_path / "repo", {"a.py": "x = 1\n"}))
    ws = await GitWorkspace.open_or_create(repo, "r1", "HEAD", tmp_path / "wt")
    write(ws.path, {"docs/baseline/README.md": "# Baseline\n"})
    stamp_index(ws.path, ws.base_sha, ["src/billing"])
    params = await baseline_params(ws)
    assert params is not None and params["pending"] == ["src/billing"]


def check(root: Path, kind: str, output: dict, **params: object) -> str:
    proof = Proof(checks=[ProofCheck(id=f"c{n}", check="x", type=kind, cause="x") for n in range(5)])
    context = ProofContext(root=root, output=output, ledger=EvidenceLedger(), inputs={"params": params})
    return run_proof(proof, context).checks[0].status


def test_first_baseline_must_cover_every_source_file(tmp_path: Path) -> None:
    write(tmp_path, {"src/a.py": "", "src/b.py": "", "node_modules/x/y.js": ""})
    one = {"modules": [{"files": ["src/a.py"]}], "pending_modules": []}
    assert check(tmp_path, "source_files_listed", one) == "fail"
    assert check(tmp_path, "source_files_listed", {**one, "pending_modules": ["src/b.py"]}) == "pass"
    assert check(tmp_path, "source_files_listed", {"modules": [], "pending_modules": ["."]}) == "fail"


def test_symbols_must_exist_and_be_documented(tmp_path: Path) -> None:
    write(tmp_path, {"a.py": "class Basket:\n    def total(self): ...\n", "doc.md": "## Basket\n### total\n"})

    def output(*methods: str) -> dict:
        symbol = {"name": "Basket", "file": "a.py", "methods": list(methods)}
        return {"modules": [{"document": "doc.md", "symbols": [symbol]}]}

    assert check(tmp_path, "symbols_documented", output("total")) == "pass"
    assert check(tmp_path, "symbols_documented", output("refund")) == "fail"
