"""AI Delegation Loop: playbook structure, proof checks, and the correction / approval loop."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pytest

from conftest import HOME, write
from sdlc_factory.cli import main
from sdlc_factory.core.planner import TEMPLATES, ensure_valid, task_inputs
from sdlc_factory.core.state import PlanStep, RunState, WorkRequest
from sdlc_factory.guardrails.proof import CHECKS, ProofContext, pluck, run_proof
from sdlc_factory.skills.playbook import add_correction, add_example, load_playbook
from sdlc_factory.skills.runtime import EvidenceLedger

TODAY = date(2026, 12, 5)


@pytest.fixture
def skill(tmp_path: Path) -> Path:
    return Path(shutil.copytree(HOME / "skills" / "code-generation", tmp_path / "code-generation"))


def test_every_skill_is_a_playbook_with_runnable_checks(registry) -> None:
    for manifest in registry.all():
        assert manifest.playbook is not None
        assert 5 <= len(manifest.playbook.proof.checks) <= 10
        assert manifest.playbook.toolbox
        assert {c.type for c in manifest.playbook.proof.checks} <= set(CHECKS)


@pytest.mark.parametrize("kind", sorted(TEMPLATES))
def test_every_template_is_a_valid_plan(kind: str, registry) -> None:
    state = RunState(request=WorkRequest(kind=kind, title="t", repo_path="."))
    steps = [
        PlanStep(id=i, skill=s, goal=g, depends_on=d, inputs=task_inputs(state, g)) for i, s, g, d in TEMPLATES[kind]
    ]
    ensure_valid(steps, registry, 24, kind)


def test_unlisted_toolbox_file_is_rejected(skill: Path) -> None:
    write(skill, {"files/helper.py": "x = 1\n"})
    with pytest.raises(ValueError, match="not listed"):
        load_playbook(skill)


def test_repeated_mistake_needs_an_explicit_rule(skill: Path) -> None:
    add_correction(skill, layer="process", wrong="Skipped callers", change="Added a step", rule=None, today=TODAY)
    with pytest.raises(ValueError, match="explicit rule"):
        add_correction(skill, layer="process", wrong="skipped callers.", change="again", rule=None, today=TODAY)
    rule = "If a signature changes, then update every caller."
    add_correction(skill, layer="process", wrong="Skipped callers", change="rule", rule=rule, today=date(2026, 12, 6))
    playbook = load_playbook(skill)  # still valid: newest first
    assert playbook.notes.index("2026-12-06") < playbook.notes.index("2026-12-05")
    assert rule in (skill / "SKILL.md").read_text(encoding="utf-8")
    assert "Skipped callers" in playbook.prompt_block()


def test_approved_examples_are_loaded_newest_first(skill: Path) -> None:
    add_example(skill, "first", TODAY)
    add_example(skill, "second", TODAY)
    assert load_playbook(skill).example == "second"


def test_proof_fails_on_claims_the_evidence_does_not_support(tmp_path: Path, registry) -> None:
    playbook = registry.get("devsecops").playbook
    assert playbook is not None
    output = {
        "files_changed": [{"path": "ghost.yml"}],
        "pull_request": {"status": "opened", "branch": "main"},
        "security_scans": [{"tool": "sast", "result": "pass"}],
    }
    report = run_proof(playbook.proof, ProofContext(root=tmp_path, output=output, ledger=EvidenceLedger()))
    failed = {c.id for c in report.failures}
    assert {"claims-match-git", "pr-opened-for-real", "scans-have-a-source", "run-branch-only"} <= failed


def test_secret_shaped_text_fails_proof(tmp_path: Path, registry) -> None:
    playbook = registry.get("docs-research").playbook
    assert playbook is not None
    ctx = ProofContext(root=tmp_path, output={"note": "AKIA" + "A" * 16}, ledger=EvidenceLedger())
    assert "no-secrets" in {c.id for c in run_proof(playbook.proof, ctx).failures}


def test_pluck_fans_out_over_lists() -> None:
    assert pluck({"a": [{"b": [1, 2]}, {"b": [3]}, {}]}, "a[].b[]") == [1, 2, 3]


def test_start_refuses_without_context7_before_calling_a_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    monkeypatch.delenv("CONTEXT7_API_KEY", raising=False)
    assert main(["start", str(tmp_path), "--kind", "upgrade"]) == 2
    assert "CONTEXT7_API_KEY" in capsys.readouterr().err
