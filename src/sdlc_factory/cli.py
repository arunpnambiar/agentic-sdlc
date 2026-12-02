"""Command-line entry point.

sdlc-factory detect <repo>                      # offline stack detection -> JSON
sdlc-factory plan   --request req.yaml          # dry-run: detect + template plan (no LLM, no MCP)
sdlc-factory tools  [--server github-read]      # list MCP tools with their policy decision
sdlc-factory run    --request req.yaml          # full run (needs ANTHROPIC_API_KEY + MCP creds)
sdlc-factory validate                           # validate mcp.json, policy, skills, conventions
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import yaml

from sdlc_factory.core.planner import TemplatePlanner, ensure_valid
from sdlc_factory.core.state import RunState, WorkRequest
from sdlc_factory.mcp.approvals import ApprovalBroker, AutoDenyBroker, ConsoleBroker
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway
from sdlc_factory.mcp.policy import PolicyEngine
from sdlc_factory.observability.logging import configure_logging
from sdlc_factory.observability.tracing import configure_tracing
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


async def _run(args: argparse.Namespace) -> int:
    from sdlc_factory.core.orchestrator import Orchestrator, OrchestratorSettings  # noqa: PLC0415
    from sdlc_factory.core.planner import LLMPlanner  # noqa: PLC0415
    from sdlc_factory.llm.provider import AnthropicProvider  # noqa: PLC0415
    from sdlc_factory.persistence.store import SQLiteStateStore  # noqa: PLC0415

    p = _paths(args)
    req = _load_request(args.request)
    llm = AnthropicProvider()
    store = SQLiteStateStore(Path(args.state_dir) / "factory.db")
    approvals: ApprovalBroker = ConsoleBroker() if args.interactive else AutoDenyBroker()
    gw = MCPGateway(MCPConfig.load(p["mcp"]), PolicyEngine.load(p["policy"], environment=req.environment), approvals)
    async with gw:
        orch = Orchestrator(
            registry=SkillRegistry(p["skills"]),
            planner=LLMPlanner(llm, p["orchestrator"]),
            llm=llm,
            store=store,
            shared_gateway=gw,
            conventions=ConventionRegistry.load(p["conventions"]),
            settings=OrchestratorSettings(worktrees_dir=Path(args.state_dir) / "worktrees"),
        )
        state = await (orch.resume(args.resume) if args.resume else orch.start(req))
    print(state.model_dump_json(indent=2, exclude={"stack": {"evidence"}}))
    return 0 if state.status == "succeeded" else 1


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
    args = ap.parse_args(argv)

    configure_logging(args.log_level)
    configure_tracing()
    handlers = {"detect": cmd_detect, "validate": cmd_validate}
    if args.cmd in handlers:
        return handlers[args.cmd](args)
    coro = {"plan": _plan, "tools": _tools, "run": _run}[args.cmd]
    return asyncio.run(coro(args))


if __name__ == "__main__":
    sys.exit(main())
