from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from sdlc_factory.observability.logging import configure_logging
from sdlc_factory.skills.registry import SkillRegistry
from sdlc_factory.stack.conventions import ConventionRegistry

HOME = Path(__file__).resolve().parents[1]
configure_logging("WARNING")


@pytest.fixture(scope="session")
def registry() -> SkillRegistry:
    return SkillRegistry(HOME / "skills")


@pytest.fixture(scope="session")
def conventions() -> ConventionRegistry:
    return ConventionRegistry.load(HOME / "conventions")


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    return root


def git_init(root: Path) -> Path:
    for cmd in (
        ["git", "init", "-q", "-b", "main"],
        ["git", "add", "-A"],
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init"],
    ):
        subprocess.run(cmd, cwd=root, check=True)
    return root
