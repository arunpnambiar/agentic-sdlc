"""The plan a person reads before approving code changes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sdlc_factory.core.state import PlanStep, RunState, StepStatus

MAX_DOCUMENT_CHARS = 20_000


def _text(item: Any) -> str:
    if isinstance(item, dict):
        return " - ".join(str(v) for v in item.values() if isinstance(v, str | int))
    return str(item)


def _step_notes(step: PlanStep, workspace: Path | None) -> list[str]:
    output = step.output or {}
    lines = [f"## {step.id} ({step.skill})", ""]
    if summary := output.get("summary"):
        lines += [str(summary), ""]
    for key, title in (("tasks", "Tasks"), ("risks", "Risks"), ("open_questions", "Open questions")):
        if items := output.get(key):
            lines += [f"**{title}**", "", *(f"- {_text(i)}" for i in items), ""]
    plan_path = output.get("plan_path")
    if plan_path and workspace:
        document = (workspace / str(plan_path)).resolve()
        if document.is_relative_to(workspace.resolve()) and document.is_file():
            lines += [document.read_text(encoding="utf-8", errors="replace")[:MAX_DOCUMENT_CHARS], ""]
    return lines


def render_plan(state: RunState) -> str:
    waiting = set(state.artifacts.get("awaiting_approval", []))
    lines = [
        f"# Plan: {state.request.title}",
        "",
        f"Run `{state.run_id}` ({state.request.kind}) is waiting for your approval. No application code has changed.",
        "",
    ]
    if state.request.description:
        lines += [state.request.description, ""]
    lines += ["## Steps", "", "| Step | Skill | Goal | After | State |", "| --- | --- | --- | --- | --- |"]
    for s in state.plan:
        status = "needs approval" if s.id in waiting else str(s.status)
        goal = " ".join(s.goal.split()).replace("|", "/")
        lines.append(f"| {s.id} | {s.skill} | {goal} | {', '.join(s.depends_on)} | {status} |")
    lines.append("")
    workspace = Path(state.workspace) if state.workspace else None
    for s in state.plan:
        if s.status is StepStatus.SUCCEEDED and s.output:
            lines += _step_notes(s, workspace)
    if state.plan_feedback:
        lines += ["## Changes you asked for", "", *(f"- {f}" for f in state.plan_feedback), ""]
    if workspace:
        lines += [f"Baseline and design documents are on branch `{state.branch}` in `{workspace}`.", ""]
    lines += [
        "## Next",
        "",
        f"- Approve and implement: `sdlc-factory go {state.run_id}`",
        f'- Ask for changes: `sdlc-factory revise {state.run_id} --feedback "..."`',
    ]
    return "\n".join(lines) + "\n"
