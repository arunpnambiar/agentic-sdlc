"""The baseline: lasting documents in ``docs/baseline/``, written on first use and kept up to date.

The index records which commit the documents describe and which modules are still missing. The engine
writes those two lines itself, because the next run trusts them to decide whether to redo the work.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sdlc_factory.core.planner import DISCOVERY_SKILL, task_inputs
from sdlc_factory.core.state import PlanStep, RunState
from sdlc_factory.guardrails.rollback import GitError, GitWorkspace
from sdlc_factory.guardrails.verification import is_document

BASELINE_SKILL = "baseline-docs"
INDEX = "docs/baseline/README.md"
MAX_CHANGED = 500
_COMMIT = re.compile(r"^Documented commit:[ \t]*`?([0-9a-f]{7,64})`?[ \t]*$", re.M)
_PENDING = re.compile(r"^Pending modules:[ \t]*(.*?)[ \t]*$", re.M)


def _read_index(root: Path) -> str | None:
    index = root / INDEX
    return index.read_text(encoding="utf-8", errors="replace") if index.is_file() else None


async def baseline_params(ws: GitWorkspace) -> dict[str, Any] | None:
    """Inputs for a baseline step, or ``None`` when the documents are current."""
    full: dict[str, Any] = {"commit": ws.base_sha}
    text = _read_index(ws.path)
    documented = _COMMIT.search(text) if text else None
    if text is None or documented is None:
        return full
    since = documented.group(1)
    try:
        changed = await ws.changed_files(since)
    except GitError:  # the commit is gone (squash merge, shallow clone): document everything again
        return full
    code = sorted(p for p in changed if not p.startswith("docs/") and not is_document(p))
    found = _PENDING.search(text)
    pending = [p.strip() for p in found.group(1).split(",") if p.strip() not in ("", "none")] if found else []
    if not code and not pending:
        return None
    return {**full, "since_commit": since, "changed_files": code[:MAX_CHANGED], "pending": pending}


def add_baseline(plan: list[PlanStep], state: RunState, params: dict[str, Any]) -> list[PlanStep]:
    """Return a copy of ``plan`` with a baseline step after discovery that everything else waits for."""
    steps = [s.model_copy(deep=True) for s in plan]
    discovery = next((s for s in steps if s.skill == DISCOVERY_SKILL), None)
    if discovery is None:
        goal = "Map the whole repository with evidence"
        discovery = PlanStep(id="baseline-discover", skill=DISCOVERY_SKILL, goal=goal, inputs=task_inputs(state, goal))
        steps.insert(0, discovery)

    by_id = {s.id: s for s in steps}
    before: set[str] = set()  # discovery and whatever it depends on: these cannot wait for the baseline
    queue = [discovery.id]
    while queue:
        sid = queue.pop()
        if sid not in before:
            before.add(sid)
            queue += by_id[sid].depends_on

    goal = "Write the baseline documents in docs/baseline/"
    baseline = PlanStep(
        id=BASELINE_SKILL,
        skill=BASELINE_SKILL,
        goal=goal,
        depends_on=[discovery.id],
        inputs=task_inputs(state, goal, params),
    )
    for step in steps:
        if step.id not in before:
            step.depends_on = [*step.depends_on, baseline.id]
    steps.insert(steps.index(discovery) + 1, baseline)
    return steps


def stamp_index(root: Path, commit: str, pending: list[str]) -> None:
    """Record what the documents now cover, replacing whatever the model wrote on those lines."""
    text = _read_index(root)
    if text is None:
        return
    body = _PENDING.sub("", _COMMIT.sub("", text)).rstrip()
    footer = f"Documented commit: {commit}\nPending modules: {', '.join(pending) or 'none'}\n"
    (root / INDEX).write_text(f"{body}\n\n{footer}", encoding="utf-8")
