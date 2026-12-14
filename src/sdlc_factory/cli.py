"""Command-line entry point.

sdlc-factory start  <repo> [--kind discovery]   # one command: needs only a model API key
sdlc-factory go     <run-id>                    # approve the plan and let it change code
sdlc-factory revise <run-id> --feedback "..."   # send the plan back with comments
sdlc-factory prove  <skill> --result out.json   # run a skill's proof on work done by any agent
sdlc-factory correct <skill> --layer ... --wrong ... --change ...   # fix the playbook, not the chat
sdlc-factory approve --run ID --step ID         # keep good work as the skill's dated example
sdlc-factory compare <run-before> <run-after>   # proof results before and after a fix
sdlc-factory detect <repo>                      # offline stack detection -> JSON
sdlc-factory plan   --request req.yaml          # dry-run: detect + template plan (no LLM, no MCP)
sdlc-factory tools  [--server github-read]      # list MCP tools with their policy decision
sdlc-factory run    --request req.yaml          # full run (needs a model API key + MCP creds)
sdlc-factory validate                           # validate mcp.json, policy, skills, conventions

Plan first: ``start`` and ``run`` stop before any code change (exit code 3) until the plan is approved with
``go``, or in the terminal with ``--interactive``. ``--auto-approve`` implements without stopping.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from sdlc_factory.core.errors import FactoryError
from sdlc_factory.core.plan_report import render_plan
from sdlc_factory.core.planner import TEMPLATES, Planner, TemplatePlanner, ensure_valid
from sdlc_factory.core.state import RunState, StepStatus, WorkRequest
from sdlc_factory.integrations.prove import prove
from sdlc_factory.llm.http_providers import create_provider, provider_problem
from sdlc_factory.mcp.approvals import ApprovalBroker, AutoDenyBroker, ConsoleBroker
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway
from sdlc_factory.mcp.policy import Environment, PolicyEngine
from sdlc_factory.observability.logging import configure_logging
from sdlc_factory.observability.tracing import configure_tracing
from sdlc_factory.persistence.store import SQLiteStateStore
from sdlc_factory.skills.playbook import add_correction, add_example
from sdlc_factory.skills.registry import SkillRegistry
from sdlc_factory.stack.conventions import ConventionRegistry
from sdlc_factory.stack.detector import StackDetector

if TYPE_CHECKING:
    from sdlc_factory.core.orchestrator import Orchestrator

HOME = Path(__file__).resolve().parents[2]
AWAITING_APPROVAL_EXIT = 3


def _paths(args: argparse.Namespace) -> dict[str, Path]:
    base = Path(args.home)
    return {
        "mcp": base / "config/mcp.json",
        "policy": base / "config/policy.yaml",
        "skills": base / "skills",
        "conventions": base / "conventions",
        "orchestrator": base / "skills/_orchestrator/ORCHESTRATOR.md",
    }


def _load_request(path: str) -> WorkRequest:
    return WorkRequest.model_validate(yaml.safe_load(Path(path).read_text("utf-8")))


def cmd_detect(args: argparse.Namespace) -> int:
    profile = StackDetector().detect(args.repo)
    print(profile.model_dump_json(indent=2, exclude={"evidence"} if not args.evidence else set()))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    p = _paths(args)
    cfg = MCPConfig.load(p["mcp"])
    PolicyEngine.load(p["policy"])
    reg = SkillRegistry(p["skills"])
    conv = ConventionRegistry.load(p["conventions"])
    print(
        json.dumps(
            {
                "servers_enabled": sorted(cfg.servers),
                "servers_disabled": cfg.disabled,
                "skills": sorted(s.id for s in reg.all()),
                "convention_packs": [c.id for c in conv.packs],
            },
            indent=2,
        )
    )
    return 0


async def _plan(args: argparse.Namespace) -> int:
    p = _paths(args)
    req = _load_request(args.request)
    state = RunState(request=req, stack=StackDetector().detect(req.repo_path))
    reg = SkillRegistry(p["skills"])
    steps, rationale = await TemplatePlanner().plan(state, reg)
    ensure_valid(steps, reg, 24, req.kind)
    conv = ConventionRegistry.load(p["conventions"])
    print(
        json.dumps(
            {
                "stack": state.stack.summary() if state.stack else None,
                "conventions": {
                    c.path or ".": conv.resolve(c).id for c in (state.stack.components if state.stack else [])
                },
                "rationale": rationale,
                "steps": [{"id": s.id, "skill": s.skill, "depends_on": s.depends_on, "goal": s.goal} for s in steps],
            },
            indent=2,
        )
    )
    return 0


async def _tools(args: argparse.Namespace) -> int:
    p = _paths(args)
    gw = MCPGateway(MCPConfig.load(p["mcp"]), PolicyEngine.load(p["policy"], environment=args.env))
    async with gw:
        for d in await gw.list_tools([args.server] if args.server else None):
            dec = gw.policy.classify(d.server, d.tool.name, annotations=d.tool.annotations)
            print(f"{dec.level.name:<12} approval={dec.requires_approval!s:<5} {d.qualified_name}  [{dec.rule_id}]")
    return 0


@contextlib.asynccontextmanager
async def _orchestrator(
    args: argparse.Namespace, environment: Environment, planner: Planner | None = None
) -> AsyncIterator[Orchestrator]:
    """A connected orchestrator. Without an explicit planner the LLM planner decides the DAG."""
    from sdlc_factory.core.orchestrator import Orchestrator, OrchestratorSettings  # noqa: PLC0415
    from sdlc_factory.core.planner import LLMPlanner  # noqa: PLC0415

    p = _paths(args)
    llm = create_provider()
    store = SQLiteStateStore(Path(args.state_dir) / "factory.db")
    approvals: ApprovalBroker = ConsoleBroker() if args.interactive else AutoDenyBroker()
    gw = MCPGateway(MCPConfig.load(p["mcp"]), PolicyEngine.load(p["policy"], environment=environment), approvals)
    async with gw:
        yield Orchestrator(
            registry=SkillRegistry(p["skills"]),
            planner=planner or LLMPlanner(llm, p["orchestrator"]),
            llm=llm,
            store=store,
            shared_gateway=gw,
            conventions=ConventionRegistry.load(p["conventions"]),
            settings=OrchestratorSettings(
                worktrees_dir=Path(args.state_dir) / "worktrees", require_plan_approval=not args.auto_approve
            ),
        )


def _awaiting(state: RunState) -> bool:
    return state.status == "awaiting_human" and bool(state.artifacts.get("awaiting_approval"))


def _exit_code(state: RunState) -> int:
    if _awaiting(state):
        return AWAITING_APPROVAL_EXIT
    return 0 if state.status == "succeeded" else 1


def _write_plan(state: RunState, state_dir: Path) -> Path:
    state_dir.mkdir(parents=True, exist_ok=True)
    path = state_dir / f"{state.run_id}.plan.md"
    path.write_text(render_plan(state), encoding="utf-8")
    return path


async def _converse(args: argparse.Namespace, orch: Orchestrator, state: RunState) -> RunState:
    """Show the plan until the person approves it or walks away. Only an explicit yes changes code."""
    while _awaiting(state):
        print(render_plan(state))
        try:
            reply = (await asyncio.to_thread(input, "approve, revise <what to change>, or abort: ")).strip()
        except EOFError:
            break
        word, _, rest = reply.partition(" ")
        try:
            if word.lower() == "approve":
                state = await orch.approve_plan(state.run_id)
            elif word.lower() == "revise" and rest.strip():
                state = await orch.revise_plan(state.run_id, rest.strip())
            elif word.lower() == "abort":
                break
        except FactoryError as exc:
            print(f"error: {exc.message}", file=sys.stderr)
    return state


async def _execute(args: argparse.Namespace, req: WorkRequest, planner: Planner | None = None) -> RunState:
    async with _orchestrator(args, req.environment, planner) as orch:
        state = await (orch.resume(args.resume) if args.resume else orch.start(req))
        return await _converse(args, orch, state) if args.interactive else state


async def _run(args: argparse.Namespace) -> int:
    state = await _execute(args, _load_request(args.request))
    print(state.model_dump_json(indent=2, exclude={"stack": {"evidence"}}))
    if _awaiting(state):
        print(f"plan waiting for approval: {_write_plan(state, Path(args.state_dir))}", file=sys.stderr)
    return _exit_code(state)


async def _decide(args: argparse.Namespace) -> int:
    """``go`` and ``revise``: act on a plan that is waiting."""
    stored = await _load_run(args, args.run_id)
    if stored is None:
        return _fail(f"unknown run {args.run_id} (run this from the same folder, with the same --state-dir)")
    if problem := provider_problem(os.environ):
        return _fail(problem)
    async with _orchestrator(args, stored.request.environment, TemplatePlanner()) as orch:
        try:
            if args.cmd == "revise":
                state = await orch.revise_plan(args.run_id, args.feedback)
            else:
                state = await orch.approve_plan(args.run_id)
        except FactoryError as exc:
            return _fail(exc.message)
        if args.interactive:
            state = await _converse(args, orch, state)
    _report(state, Path(state.request.repo_path), Path(args.state_dir))
    return _exit_code(state)


def _fail(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return 2


def _preflight(args: argparse.Namespace) -> tuple[Path, str | None]:
    """Everything ``start`` needs, checked before any model call is paid for."""
    repo = Path(args.repo).resolve()
    if not (repo / ".git").exists():
        return repo, f"{repo} is not a git repository (run `git init` and commit first)"
    if problem := provider_problem(os.environ):
        return repo, problem
    p = _paths(args)
    registry, servers = SkillRegistry(p["skills"]), MCPConfig.load(p["mcp"]).servers
    needed = {s for _, skill, _, _ in TEMPLATES[args.kind] for s in registry.get(skill).required_servers}
    if missing := sorted(needed - set(servers)):
        hint = " (set CONTEXT7_API_KEY)" if "context7" in missing else ""
        return repo, f"kind '{args.kind}' needs these MCP servers: {', '.join(missing)}{hint}"
    return repo, None


async def _start(args: argparse.Namespace) -> int:
    """Zero-config run: no request file, deterministic template plan, local workspace tools."""
    repo, problem = _preflight(args)
    if problem:
        return _fail(problem)
    req = WorkRequest.model_validate(
        {
            "kind": args.kind,
            "title": args.title or f"{args.kind} run for {repo.name}",
            "description": args.description,
            "repo_path": str(repo),
        }
    )
    args.resume = None
    state = await _execute(args, req, TemplatePlanner())
    _report(state, repo, Path(args.state_dir))
    return _exit_code(state)


def _report(state: RunState, repo: Path, state_dir: Path) -> None:
    print(f"run {state.run_id}: {state.status}")
    for step in state.plan:
        print(f"  {step.id} [{step.skill}] {step.status}")
        proof = ((step.attempts[-1].verification or {}).get("proof") or {}) if step.attempts else {}
        for check in proof.get("checks", []):
            if check["status"] != "n/a":
                print(f"      {check['status'].upper()} {check['id']}: {check['evidence']}")
        for item in proof.get("unverifiable", []):
            print(f"      CHECK BY HAND: {item}")
    for error in state.errors:
        print(f"  error: {json.dumps(error, default=str)}")
    state_dir.mkdir(parents=True, exist_ok=True)
    report = state_dir / f"{state.run_id}.json"
    report.write_text(state.model_dump_json(indent=2, exclude={"stack": {"evidence"}}), encoding="utf-8")
    print(f"report: {report}")
    git = shutil.which("git")
    if git and state.branch:
        cmd = [git, "-C", str(repo), "diff", "--binary", f"HEAD...{state.branch}"]
        diff = subprocess.run(cmd, capture_output=True, check=False).stdout
        if diff:
            patch = state_dir / f"{state.run_id}.patch"
            patch.write_bytes(diff)
            print(f"changes: branch {state.branch}, patch {patch}")
    if _awaiting(state):
        print(f"plan: {_write_plan(state, state_dir)}")
        print(f"approve: sdlc-factory go {state.run_id}")
        print(f'revise:  sdlc-factory revise {state.run_id} --feedback "..."')


def cmd_correct(args: argparse.Namespace) -> int:
    skill = SkillRegistry(_paths(args)["skills"]).get(args.skill)
    try:
        add_correction(
            skill.root, layer=args.layer, wrong=args.wrong, change=args.change, rule=args.rule, today=date.today()
        )
    except ValueError as exc:
        return _fail(str(exc))
    print(f"recorded in {skill.root / 'notes.md'}. Re-run the job from scratch, then `sdlc-factory compare`.")
    return 0


async def _load_run(args: argparse.Namespace, run_id: str) -> RunState | None:
    return await SQLiteStateStore(Path(args.state_dir) / "factory.db").load(run_id)


async def _approve(args: argparse.Namespace) -> int:
    state = await _load_run(args, args.run)
    step = next((s for s in state.plan if s.id == args.step), None) if state else None
    if state is None or step is None or step.status is not StepStatus.SUCCEEDED:
        return _fail("approve needs an existing run and a step that succeeded")
    skill = SkillRegistry(_paths(args)["skills"]).get(step.skill)
    body = json.dumps(step.output, indent=2, default=str)
    content = f"# Approved {skill.id} result\n\nRequest: {state.request.title}\n\n```json\n{body}\n```\n"
    print(f"saved {add_example(skill.root, content, date.today())} (review it for private data before committing)")
    return 0


async def _compare(args: argparse.Namespace) -> int:
    runs = [await _load_run(args, args.before), await _load_run(args, args.after)]
    if runs[0] is None or runs[1] is None:
        return _fail("unknown run id")
    results: dict[tuple[str, str], list[str]] = {}
    for i, state in enumerate((runs[0], runs[1])):
        for step in state.plan:
            proof = ((step.attempts[0].verification or {}).get("proof") or {}) if step.attempts else {}
            for check in proof.get("checks", []):
                results.setdefault((step.id, check["id"]), ["-", "-"])[i] = check["status"]
    print("first-pass proof results (before -> after)")
    for (step_id, check_id), (before, after) in sorted(results.items()):
        marker = "  <- changed" if before != after else ""
        print(f"  {step_id}/{check_id}: {before} -> {after}{marker}")
    return 0


async def _prove(args: argparse.Namespace) -> int:
    registry = SkillRegistry(_paths(args)["skills"])
    params = dict(item.split("=", 1) for item in args.param if "=" in item)
    try:
        report = await prove(registry, args.skill, Path(args.repo), Path(args.result), base=args.base, params=params)
    except ValueError as exc:
        return _fail(str(exc))
    for line in report.lines():
        print(line)
    for item in report.unverifiable:
        print(f"CHECK BY HAND: {item}")
    failed, unknown = len(report.failures), sum(c.status == "unverifiable" for c in report.checks)
    print(f"{failed} failed, {unknown} cannot be checked outside the factory runtime")
    return 0 if report.passed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="sdlc-factory")
    ap.add_argument("--home", default=str(HOME), help="factory home (config/, skills/, conventions/)")
    ap.add_argument("--log-level", default="WARNING")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect")
    d.add_argument("repo")
    d.add_argument("--evidence", action="store_true")
    sub.add_parser("validate")
    pl = sub.add_parser("plan")
    pl.add_argument("--request", required=True)
    t = sub.add_parser("tools")
    t.add_argument("--server")
    t.add_argument("--env", default="dev")
    r = sub.add_parser("run")
    r.add_argument("--request", required=True)
    r.add_argument("--resume")
    r.add_argument("--interactive", action="store_true", help="approve the plan and gated tool calls here")
    r.add_argument("--auto-approve", action="store_true", help="implement without waiting for plan approval")
    r.add_argument("--state-dir", default=".factory")
    s = sub.add_parser("start")
    s.add_argument("repo", help="path to the git repository to work on")
    s.add_argument("--kind", default="discovery", choices=sorted(TEMPLATES))
    s.add_argument("--title")
    s.add_argument("--description", default="")
    s.add_argument("--interactive", action="store_true", help="approve the plan and gated tool calls here")
    s.add_argument("--auto-approve", action="store_true", help="implement without waiting for plan approval")
    s.add_argument("--state-dir", default=".factory")
    for name in ("go", "revise"):
        decide = sub.add_parser(name)
        decide.add_argument("run_id")
        decide.add_argument("--interactive", action="store_true")
        decide.add_argument("--state-dir", default=".factory")
        decide.set_defaults(auto_approve=False)
        if name == "revise":
            decide.add_argument("--feedback", required=True, help="what to change in the plan")
    v = sub.add_parser("prove")
    v.add_argument("skill")
    v.add_argument("--result", required=True, help="JSON result written by the agent")
    v.add_argument("--repo", default=".")
    v.add_argument("--base", default="HEAD", help="git ref the work started from")
    v.add_argument("--param", action="append", default=[], metavar="KEY=VALUE")
    c = sub.add_parser("correct")
    c.add_argument("skill")
    c.add_argument("--layer", required=True, choices=["process", "toolbox", "proof"])
    c.add_argument("--wrong", required=True, help="what went wrong")
    c.add_argument("--change", required=True, help="what you changed in the skill folder")
    c.add_argument("--rule", help="explicit rule to add under Decisions (required for a repeated mistake)")
    a = sub.add_parser("approve")
    a.add_argument("--run", required=True)
    a.add_argument("--step", required=True)
    a.add_argument("--state-dir", default=".factory")
    m = sub.add_parser("compare")
    m.add_argument("before")
    m.add_argument("after")
    m.add_argument("--state-dir", default=".factory")
    args = ap.parse_args(argv)

    configure_logging(args.log_level)
    configure_tracing()
    handlers = {"detect": cmd_detect, "validate": cmd_validate, "correct": cmd_correct}
    if args.cmd in handlers:
        return handlers[args.cmd](args)
    commands = {
        "plan": _plan,
        "tools": _tools,
        "run": _run,
        "start": _start,
        "go": _decide,
        "revise": _decide,
        "approve": _approve,
        "compare": _compare,
        "prove": _prove,
    }
    coro = commands[args.cmd]
    return asyncio.run(coro(args))


if __name__ == "__main__":
    sys.exit(main())
