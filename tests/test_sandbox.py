from pathlib import Path

import pytest

from sdlc_factory.core.errors import SandboxViolationError
from sdlc_factory.guardrails.sandbox import CommandRunner


def test_versioned_python_is_allowed(tmp_path: Path) -> None:
    argv = CommandRunner()._prepare(["python3.13", "-c", "pass"], tmp_path)
    assert argv[0] == "python3.13"


def test_unlisted_executable_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(SandboxViolationError):
        CommandRunner()._prepare(["curl", "https://example.com"], tmp_path)


def test_lookalike_python_name_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(SandboxViolationError):
        CommandRunner()._prepare(["python3.x-evil", "-c", "pass"], tmp_path)
