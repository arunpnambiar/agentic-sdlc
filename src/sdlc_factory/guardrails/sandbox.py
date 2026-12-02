"""Constrained command execution for verification gates.

* argv only (no shell), executable allow-list, scrubbed environment, wall-clock timeout,
  process-group kill on timeout, output tail capture.
* In production, wrap this runner in an ephemeral container / microVM (gVisor, Firecracker)
  with network egress limited to the package-registry mirror.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import signal
import sys
import time
from pathlib import Path

from pydantic import BaseModel

from sdlc_factory.core.errors import SandboxViolationError

DEFAULT_ALLOWED = {
    "python",
    "python3",
    "pytest",
    "ruff",
    "mypy",
    "uv",
    "pip",
    "node",
    "npm",
    "npx",
    "pnpm",
    "yarn",
    "bun",
    "tsc",
    "eslint",
    "biome",
    "prettier",
    "vitest",
    "jest",
    "playwright",
    "java",
    "mvn",
    "mvnw",
    "gradle",
    "gradlew",
    "go",
    "gofmt",
    "golangci-lint",
    "cargo",
    "rustc",
    "dotnet",
    "php",
    "composer",
    "bundle",
    "rake",
    "rspec",
    "flutter",
    "dart",
    "git",
    "semgrep",
    "gitleaks",
    "trivy",
    "osv-scanner",
    "hadolint",
    "docker",
}
ENV_PASSTHROUGH = {
    "PATH",
    "HOME",
    "LANG",
    "LC_ALL",
    "TMPDIR",
    "JAVA_HOME",
    "GOPATH",
    "GOCACHE",
    "CARGO_HOME",
    "RUSTUP_HOME",
    "NODE_OPTIONS",
    "PNPM_HOME",
    "UV_CACHE_DIR",
    "PIP_INDEX_URL",
    "MAVEN_OPTS",
    "GRADLE_USER_HOME",
    "DOTNET_CLI_TELEMETRY_OPTOUT",
    "VIRTUAL_ENV",
}
TAIL = 6_000


class CommandResult(BaseModel):
    cmd: list[str]
    returncode: int | None
    output_tail: str
    duration_s: float
    timed_out: bool = False
    missing_executable: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


class CommandRunner:
    def __init__(self, allowed: set[str] | None = None) -> None:
        self.allowed = allowed or DEFAULT_ALLOWED

    def _prepare(self, cmd: list[str], cwd: Path) -> list[str]:
        argv = [sys.executable if a == "{python}" else a for a in cmd]
        exe = Path(argv[0]).name
        if re.fullmatch(r"python3\.\d+", exe):  # versioned interpreters, e.g. python3.13
            exe = "python3"
        if exe not in self.allowed:
            raise SandboxViolationError(f"executable '{exe}' not in sandbox allow-list")
        if argv[0].startswith("./"):
            local = (cwd / argv[0]).resolve()
            if not local.is_relative_to(cwd.resolve()):
                raise SandboxViolationError("wrapper script escapes workspace")
        return argv

    async def run(self, cmd: list[str], *, cwd: Path, timeout_s: float = 900) -> CommandResult:
        argv = self._prepare(cmd, cwd)
        env = {k: v for k, v in os.environ.items() if k in ENV_PASSTHROUGH}
        env.update({"CI": "true", "NO_COLOR": "1", "FORCE_COLOR": "0"})
        started = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=str(cwd),
                env=env,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                start_new_session=True,
            )
        except FileNotFoundError:
            return CommandResult(
                cmd=argv,
                returncode=None,
                output_tail=f"executable not found: {argv[0]}",
                duration_s=0.0,
                missing_executable=True,
            )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
            timed_out = False
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out, _ = await proc.communicate()
            timed_out = True
        text = (out or b"").decode("utf-8", errors="replace")
        return CommandResult(
            cmd=argv,
            returncode=proc.returncode,
            output_tail=text[-TAIL:],
            duration_s=round(time.monotonic() - started, 2),
            timed_out=timed_out,
        )
