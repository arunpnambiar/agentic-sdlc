"""Run a skill's proof on work produced by any agent: result JSON + the repository's git diff.

There is no tool-call log here, so checks that depend on it are reported as unverifiable, never as passed.
"""

from __future__ import annotations

import json
from pathlib import Path

from sdlc_factory.core.errors import FactoryError
from sdlc_factory.guardrails.proof import ProofContext, ProofReport, run_proof
from sdlc_factory.guardrails.rollback import GitWorkspace
from sdlc_factory.skills.registry import SkillRegistry
from sdlc_factory.skills.runtime import EvidenceLedger

RESULT_DIR = ".sdlc/"


def _load(result: Path) -> object:
    try:
        return json.loads(result.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read result {result}: {exc}") from exc


def _locate(repo: Path, result: Path) -> tuple[Path, str]:
    """The repository root, and the result file's path inside it ("" when it lives elsewhere)."""
    root, resolved = repo.resolve(), result.resolve()
    if not (root / ".git").exists():
        raise ValueError(f"{root} is not the top of a git repository")
    return root, resolved.relative_to(root).as_posix() if resolved.is_relative_to(root) else ""


async def prove(
    registry: SkillRegistry, skill_id: str, repo: Path, result: Path, *, base: str, params: dict[str, str]
) -> ProofReport:
    try:
        skill = registry.get(skill_id.removeprefix("sdlc-"))
        output = _load(result)
        errors = sorted(registry.validator(skill.output_schema).iter_errors(output), key=str)
        if errors or not isinstance(output, dict):
            detail = errors[0].message if errors else "not a JSON object"
            raise ValueError(f"result does not match the {skill.id} output schema: {detail}")
        if skill.playbook is None:
            raise ValueError(f"{skill.id} has no playbook")
        root, skip = _locate(repo, result)
        workspace = GitWorkspace(root, "", base)
        changed = {p for p in await workspace.changed_files(base) if p != skip and not p.startswith(RESULT_DIR)}
        context = ProofContext(
            root=root,
            output=output,
            ledger=EvidenceLedger(),
            inputs={"params": params},
            changed=changed,
            written=changed,
            added=await workspace.added_text(base, changed),
            allowed_handoffs={h.to for h in skill.handoffs},
            has_ledger=False,
        )
    except FactoryError as exc:
        raise ValueError(exc.message) from exc
    return run_proof(skill.playbook.proof, context)
