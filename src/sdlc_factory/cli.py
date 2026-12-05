"""Command-line entry point.

sdlc-factory start  <repo> [--kind discovery]   # one command: needs only a model API key
sdlc-factory export <repo> [--for codex,...]    # use the skills inside Codex, Copilot, Antigravity, Claude Code
sdlc-factory prove  <skill> --result out.json   # run a skill's proof on work done by any agent
sdlc-factory correct <skill> --layer ... --wrong ... --change ...   # fix the playbook, not the chat
sdlc-factory approve --run ID --step ID         # keep good work as the skill's dated example
sdlc-factory compare <run-before> <run-after>   # proof results before and after a fix
sdlc-factory detect <repo>                      # offline stack detection -> JSON
sdlc-factory plan   --request req.yaml          # dry-run: detect + template plan (no LLM, no MCP)
sdlc-factory tools  [--server github-read]      # list MCP tools with their policy decision
sdlc-factory run    --request req.yaml          # full run (needs a model API key + MCP creds)
sdlc-factory validate                           # validate mcp.json, policy, skills, conventions
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import yaml

from sdlc_factory.core.planner import TEMPLATES, Planner, TemplatePlanner, ensure_valid
from sdlc_factory.core.state import RunState, StepStatus, WorkRequest
from sdlc_factory.integrations.export import TOOL_DIRS, export_skills
from sdlc_factory.integrations.prove import prove
from sdlc_factory.llm.http_providers import create_provider, provider_problem
from sdlc_factory.mcp.approvals import ApprovalBroker, AutoDenyBroker, ConsoleBroker
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway
from sdlc_factory.mcp.policy import PolicyEngine
from sdlc_factory.observability.logging import configure_logging
from sdlc_factory.observability.tracing import configure_tracing
from sdlc_factory.persistence.store import SQLiteStateStore
from sdlc_factory.skills.playbook import add_correction, add_example
from sdlc_factory.skills.registry import SkillRegistry
from sdlc_factory.stack.conventions import ConventionRegistry
from sdlc_factory.stack.detector import StackDetector

HOME = Path(__file__).resolve().parents[2]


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
    ensure_valid(steps, reg, 24)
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


async def _execute(args: argparse.Namespace, req: WorkRequest, planner: Planner | None = None) -> RunState:
    """Run (or resume) a request. Without an explicit planner the LLM planner decides the DAG."""
    from sdlc_factory.core.orchestrator import Orchestrator, OrchestratorSettings  # noqa: PLC0415
    from sdlc_factory.core.planner import LLMPlanner  # noqa: PLC0415

    p = _paths(args)
    llm = create_provider()
    store = SQLiteStateStore(Path(args.state_dir) / "factory.db")
    approvals: ApprovalBroker = ConsoleBroker() if args.interactive else AutoDenyBroker()
    gw = MCPGateway(MCPConfig.load(p["mcp"]), PolicyEngine.load(p["policy"], environment=req.environment), approvals)
    async with gw:
        orch = Orchestrator(
            registry=SkillRegistry(p["skills"]),
            planner=planner or LLMPlanner(llm, p["orchestrator"]),
            llm=llm,
            store=store,
            shared_gateway=gw,
            conventions=ConventionRegistry.load(p["conventions"]),
            settings=OrchestratorSettings(worktrees_dir=Path(args.state_dir) / "worktrees"),
        )
        return await (orch.resume(args.resume) if args.resume else orch.start(req))


async def _run(args: argparse.Namespace) -> int:
    state = await _execute(args, _load_request(args.request))
    print(state.model_dump_json(indent=2, exclude={"stack": {"evidence"}}))
    return 0 if state.status == "succeeded" else 1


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
    return 0 if state.status == "succeeded" else 1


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


def cmd_export(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    tools = [t.strip() for t in args.tools.split(",") if t.strip()]
    if unknown := sorted(set(tools) - set(TOOL_DIRS)):
        return _fail(f"unknown tool(s) {', '.join(unknown)}; choose from {', '.join(sorted(TOOL_DIRS))}")
    if not repo.is_dir():
        return _fail(f"{repo} is not a directory")
    try:
        written = export_skills(SkillRegistry(_paths(args)["skills"]), repo, tools)
    except ValueError as exc:
        return _fail(str(exc))
    for path in written:
        print(f"wrote {path.relative_to(repo)}")
    print("Commit these files, then ask your coding agent for the job (for example: reverse engineer this repo).")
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
    r.add_argument("--interactive", action="store_true", help="approve gated tool calls in the terminal")
    r.add_argument("--state-dir", default=".factory")
    s = sub.add_parser("start")
    s.add_argument("repo", help="path to the git repository to work on")
    s.add_argument("--kind", default="discovery", choices=sorted(TEMPLATES))
    s.add_argument("--title")
    s.add_argument("--description", default="")
    s.add_argument("--interactive", action="store_true")
    s.add_argument("--state-dir", default=".factory")
    e = sub.add_parser("export")
    e.add_argument("repo", help="your application repository")
    e.add_argument("--for", dest="tools", default=",".join(sorted(TOOL_DIRS)), help="comma-separated tool names")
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
    handlers = {"detect": cmd_detect, "validate": cmd_validate, "correct": cmd_correct, "export": cmd_export}
    if args.cmd in handlers:
        return handlers[args.cmd](args)
    commands = {
        "plan": _plan,
        "tools": _tools,
        "run": _run,
        "start": _start,
        "approve": _approve,
        "compare": _compare,
        "prove": _prove,
    }
    coro = commands[args.cmd]
    return asyncio.run(coro(args))


if __name__ == "__main__":
    sys.exit(main())
