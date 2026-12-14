"""Verification pipeline: static grounding checks first, then the stack's own gates.

Gate order (cheapest -> most expensive, stop at first required failure):
  grounding (syntax/imports/citations/claims) -> format -> lint -> typecheck -> build -> test -> extra
The failing gate's output tail becomes the next refinement's feedback.
Toolchain-missing errors are *infrastructure* errors: they fail the step without burning refinements.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from sdlc_factory.guardrails import hallucination as hc
from sdlc_factory.guardrails.sandbox import CommandRunner
from sdlc_factory.observability.logging import get_logger
from sdlc_factory.observability.tracing import tracer
from sdlc_factory.skills.runtime import EvidenceLedger
from sdlc_factory.stack.conventions import ConventionPack
from sdlc_factory.stack.detector import Component

log = get_logger(__name__)


class GateResult(BaseModel):
    name: str
    component: str
    passed: bool
    required: bool = True
    output_tail: str = ""
    duration_s: float = 0.0


class VerificationReport(BaseModel):
    passed: bool
    infra_error: bool = False
    gates: list[GateResult] = Field(default_factory=list)

    def feedback(self) -> str:
        failed = [g for g in self.gates if not g.passed and g.required]
        return "\n\n".join(f"[gate {g.name} @ {g.component or '.'}]\n{g.output_tail[-3000:]}" for g in failed)


class Verifier:
    def __init__(self, runner: CommandRunner | None = None) -> None:
        self.runner = runner or CommandRunner()

    async def verify(
        self,
        workspace: Path,
        targets: list[tuple[Component, ConventionPack]],
        changed: set[str],
        output: dict[str, Any],
        ledger: EvidenceLedger,
    ) -> VerificationReport:
        with tracer().start_as_current_span("verify", attributes={"factory.changed_files": len(changed)}):
            gates: list[GateResult] = []
            findings = hc.citation_findings(output, ledger) + hc.claim_findings(output, changed)
            touched = [(c, p) for c, p in targets if any(_under(f, c.path) for f in changed)] or targets[:1]
            for comp, _ in touched:
                files = sorted(f for f in changed if _under(f, comp.path))
                if comp.ecosystem == "python":
                    findings += hc.python_findings(workspace, files, comp)
                elif comp.ecosystem == "node":
                    findings += hc.js_findings(workspace, files, comp)
            gates.append(
                GateResult(name="grounding", component="", passed=not findings, output_tail="\n".join(findings))
            )
            if findings:
                return VerificationReport(passed=False, gates=gates)
            # Prose cannot break a build, and "format" gates would rewrite code the step never touched.
            if changed and all(is_document(f) for f in changed):
                return VerificationReport(passed=True, gates=gates)

            for comp, pack in touched:
                cwd = workspace / comp.path
                for gate in pack.gates:
                    res = await self.runner.run(gate.cmd, cwd=cwd, timeout_s=gate.timeout_s)
                    gr = GateResult(
                        name=gate.name,
                        component=comp.path,
                        passed=res.ok,
                        required=gate.required,
                        output_tail=res.output_tail,
                        duration_s=res.duration_s,
                    )
                    gates.append(gr)
                    log.info("gate", gate=gate.name, component=comp.path or ".", passed=res.ok, s=res.duration_s)
                    if res.missing_executable and gate.required:
                        return VerificationReport(passed=False, infra_error=True, gates=gates)
                    if not res.ok and gate.required:
                        return VerificationReport(passed=False, gates=gates)
            return VerificationReport(passed=True, gates=gates)


def is_document(path: str) -> bool:
    """Prose only. `.txt` is excluded on purpose: requirements.txt and CMakeLists.txt change builds."""
    return path.lower().endswith((".md", ".rst", ".adoc"))


def _under(path: str, prefix: str) -> bool:
    return not prefix or path == prefix or path.startswith(prefix.rstrip("/") + "/")
