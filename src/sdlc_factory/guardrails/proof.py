"""The proof layer: deterministic checks of a skill result against evidence outside the draft.

Evidence sources: the tool-call ledger, the workspace files, the git diff, upstream outputs and the
request. Model self-review is never evidence. Each check returns one line: pass/fail plus why.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from sdlc_factory.guardrails import hallucination as hc
from sdlc_factory.skills.playbook import Proof, ProofCheck, When
from sdlc_factory.skills.runtime import EvidenceLedger

Status = Literal["pass", "fail", "n/a", "unverifiable"]
Verdict = tuple[Status, str]

_REF = re.compile(r"^([^\s:]+)(?::(\d+)(?:-(\d+))?)?$")
_SOURCE = re.compile(r"\.(py|js|jsx|ts|tsx|mjs|cjs|java|kt|go|rs|cs|rb|php)$")
_CODE = re.compile(r"\.(py|js|jsx|ts|tsx|mjs|cjs|java|kt|go|rs|cs|rb|php|c|cc|cpp|h|hpp|swift|scala|vue|svelte|dart)$")
_NOT_OURS = frozenset(
    {
        ".git",
        ".factory",
        ".sdlc",
        ".venv",
        "venv",
        "node_modules",
        "vendor",
        "third_party",
        "dist",
        "build",
        "target",
        "out",
        "bin",
        "obj",
        "coverage",
        ".next",
        "__pycache__",
    }
)
_TEST = re.compile(r"(^|/)(tests?|__tests__|e2e|specs?)/|(^|/)test_|(_test|\.test|\.spec)\.|Tests?\.(java|kt|cs)$")
_MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_SECRETS = re.compile(
    r"AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)


@dataclass(slots=True)
class ProofContext:
    root: Path
    output: dict[str, Any]
    ledger: EvidenceLedger
    inputs: dict[str, Any] = field(default_factory=dict)
    upstream: dict[str, Any] = field(default_factory=dict)
    changed: set[str] = field(default_factory=set)  # git diff since the step started
    written: set[str] = field(default_factory=set)  # written through the workspace tool this attempt
    added: dict[str, str] = field(default_factory=dict)  # path -> lines this step added
    tools_offered: set[str] = field(default_factory=set)
    allowed_handoffs: set[str] = field(default_factory=set)
    has_ledger: bool = True  # False when another agent did the work and no tool calls were recorded


class CheckResult(BaseModel):
    id: str
    status: Status
    evidence: str
    layer: str
    cause: str


class ProofReport(BaseModel):
    passed: bool
    checks: list[CheckResult] = Field(default_factory=list)
    unverifiable: list[str] = Field(default_factory=list)

    @property
    def failures(self) -> list[CheckResult]:
        return [c for c in self.checks if c.status == "fail"]

    def lines(self) -> list[str]:
        return [f"{c.status.upper()} {c.id}: {c.evidence}" for c in self.checks]

    def feedback(self) -> str:
        return "\n".join(f"[proof {c.id} / {c.layer}] {c.evidence} (see: {c.cause})" for c in self.failures)

    def diagnosis(self) -> str:
        return "; ".join(f"{c.layer}: {c.cause}" for c in self.failures)


# ---- helpers -------------------------------------------------------------------------------------
def pluck(data: Any, path: str) -> list[Any]:
    """Values at a dotted path; ``name[]`` fans out over a list. Missing parts yield nothing."""
    nodes = [data]
    for part in path.split("."):
        key, fan = (part[:-2], True) if part.endswith("[]") else (part, False)
        found: list[Any] = []
        for node in nodes:
            if not isinstance(node, dict) or node.get(key) is None:
                continue
            value = node[key]
            if fan and isinstance(value, list):
                found.extend(value)
            elif not fan:
                found.append(value)
        nodes = found
    return nodes


def _norm(path: str) -> str:
    return path.replace("\\", "/").removeprefix("./")


def _applies(when: When | None, ctx: ProofContext) -> bool:
    if when is None:
        return True
    if when.param is not None:
        values = pluck(ctx.inputs.get("params", {}), when.param)
    else:
        values = pluck(ctx.output, when.output or "")
    if when.present is not None:
        return bool([v for v in values if v not in ("", [], {})]) is when.present
    return any(v in when.equals for v in values)


def _strings(ctx: ProofContext, path: str, ignore: list[str]) -> list[str]:
    return [str(v) for v in pluck(ctx.output, path) if str(v) and str(v) not in ignore]


def _evidence_refs(node: Any, key: str = "") -> list[str]:
    if isinstance(node, dict):
        return [r for k, v in node.items() for r in _evidence_refs(v, k)]
    if isinstance(node, list):
        return [r for item in node for r in _evidence_refs(item, key)]
    if key == "evidence" and isinstance(node, str) and re.match(r"^[^\s:]+:\d+(-\d+)?$", node):
        return [node]
    return []


def _refs(check: ProofCheck, ctx: ProofContext) -> list[str]:
    return _strings(ctx, check.field, check.ignore) if check.field else _evidence_refs(ctx.output)


def _inside(root: Path, rel: str) -> Path | None:
    p = (root / rel).resolve()
    return p if p.is_relative_to(root.resolve()) else None


def _read(root: Path, rel: str) -> str:
    p = _inside(root, rel)
    if p is None or not p.is_file():
        return ""
    return p.read_text(encoding="utf-8", errors="replace")


def _bad(items: list[str], what: str) -> Verdict:
    return "fail", f"{what}: {', '.join(items[:8])}"


def _all_ok(total: int, what: str, bad: list[str], problem: str) -> Verdict:
    if bad:
        return _bad(bad, problem)
    return ("pass", f"{total} {what} verified") if total else ("n/a", f"no {what} claimed")


def _matches(globs: str, names: set[str] | list[str]) -> list[str]:
    return [n for n in names for g in globs.split("|") if fnmatch.fnmatchcase(n, g)]


def _successful(ctx: ProofContext) -> list[dict[str, Any]]:
    return [c for c in ctx.ledger.calls if not c["is_error"]]


def _claimed(ctx: ProofContext) -> set[str]:
    items = ctx.output.get("files_changed", []) or []
    return {_norm(str(f.get("path") if isinstance(f, dict) else f)) for f in items}


# ---- check implementations -----------------------------------------------------------------------
def _citations_fetched(_: ProofCheck, ctx: ProofContext) -> Verdict:
    findings = hc.citation_findings(ctx.output, ctx.ledger)
    total = len(ctx.output.get("doc_citations", []) or [])
    return _all_ok(total, "citations", findings, "ungrounded")


def _evidence_resolves(check: ProofCheck, ctx: ProofContext) -> Verdict:
    refs = _refs(check, ctx)
    bad: list[str] = []
    for ref in refs:
        m = _REF.match(ref)
        p = _inside(ctx.root, m.group(1)) if m else None
        if m is None or p is None or not p.is_file():
            bad.append(f"'{ref}' does not exist")
        elif m.group(2) and int(m.group(3) or m.group(2)) > len(p.read_bytes().splitlines()):
            bad.append(f"'{ref}' is past the end of the file")
    return _all_ok(len(refs), "file references", bad, "unresolved")


def _evidence_was_read(check: ProofCheck, ctx: ProofContext) -> Verdict:
    files = sorted({_norm(r.split(":", 1)[0]) for r in _refs(check, ctx)})
    read = {_norm(f) for f in ctx.ledger.files_read}
    searched = "\n".join(ctx.ledger.texts)
    bad = [f for f in files if f not in read and f"{f}:" not in searched]
    return _all_ok(len(files), "cited files", bad, "cited but never read in this step")


def _tool_called(check: ProofCheck, ctx: ProofContext) -> Verdict:
    globs = check.tool or ""
    hits = _matches(globs, [c["tool"] for c in _successful(ctx)])
    if hits:
        return "pass", f"called {hits[0]}"
    if check.if_available and not _matches(globs, ctx.tools_offered):
        return "unverifiable", f"no tool matching {globs} is connected"
    return "fail", f"no successful call to {globs}"


def _tool_not_called(check: ProofCheck, ctx: ProofContext) -> Verdict:
    hits = _matches(check.tool or "", [c["tool"] for c in _successful(ctx)])
    return _bad(sorted(set(hits)), "called without permission in params") if hits else ("pass", "not called")


def _input_ref_fetched(check: ProofCheck, ctx: ProofContext) -> Verdict:
    refs = [str(v) for v in pluck(ctx.inputs, check.field or "")]
    if not refs:
        return "n/a", f"request has no {check.field}"
    globs = check.tool or ""
    for call in _successful(ctx):
        if _matches(globs, [call["tool"]]) and any(r in json.dumps(call["args"], default=str) for r in refs):
            return "pass", f"{refs[0]} fetched via {call['tool']}"
    if check.if_available and not _matches(globs, ctx.tools_offered):
        return "unverifiable", f"no tool matching {globs} is connected"
    return "fail", f"{refs[0]} was never fetched"


def _values_in_tool_results(check: ProofCheck, ctx: ProofContext) -> Verdict:
    values = _strings(ctx, check.field or "", check.ignore)
    seen = "\n".join(ctx.ledger.texts)
    return _all_ok(len(values), "values", [v for v in values if v not in seen], "not found in any tool result")


def _values_in_changed_files(check: ProofCheck, ctx: ProofContext) -> Verdict:
    values = _strings(ctx, check.field or "", check.ignore)
    text = "\n".join(_read(ctx.root, p) for p in sorted(ctx.changed))
    return _all_ok(len(values), "values", [v for v in values if v not in text], "not found in any changed file")


def _values_match(check: ProofCheck, ctx: ProofContext) -> Verdict:
    values = _strings(ctx, check.field or "", check.ignore)
    rx = re.compile(check.pattern or "")
    return _all_ok(len(values), "values", [v[:80] for v in values if not rx.search(v)], "breaks the rule")


def _upstream_values_covered(check: ProofCheck, ctx: ProofContext) -> Verdict:
    wanted = sorted({str(v) for out in ctx.upstream.values() for v in pluck(out, check.source or "")})
    have = set(_strings(ctx, check.field or "", check.ignore))
    if not wanted:
        return "n/a", "upstream supplied nothing to cover"
    return _all_ok(len(wanted), "upstream items", [w[:80] for w in wanted if w not in have], "not covered")


def _claims_match_writes(_: ProofCheck, ctx: ProofContext) -> Verdict:
    claimed = _claimed(ctx)
    bad = [f"'{p}' claimed but not modified" for p in sorted(claimed - ctx.changed)]
    bad += [f"'{p}' modified but not declared" for p in sorted(ctx.written - claimed)]
    return _all_ok(len(claimed | ctx.written), "changed files", bad, "files_changed disagrees with git")


def _paths_exist(check: ProofCheck, ctx: ProofContext) -> Verdict:
    paths = _strings(ctx, check.field or "", check.ignore)
    bad = [p for p in paths if (q := _inside(ctx.root, p)) is None or not q.exists()]
    return _all_ok(len(paths), "paths", bad, "missing from the workspace")


def _paths_in_diff(check: ProofCheck, ctx: ProofContext) -> Verdict:
    paths = _strings(ctx, check.field or "", check.ignore)
    return _all_ok(len(paths), "paths", [p for p in paths if _norm(p) not in ctx.changed], "not in the git diff")


def _diff_only(check: ProofCheck, ctx: ProofContext) -> Verdict:
    rx = re.compile(check.paths or "")
    bad = [p for p in sorted(ctx.added) if not rx.search(p)]  # every file this step wrote, all attempts
    return _all_ok(len(ctx.added), "written files", bad, "outside the allowed paths")


def _tests_with_source(_: ProofCheck, ctx: ProofContext) -> Verdict:
    source = sorted(p for p in ctx.changed if _SOURCE.search(p) and not _TEST.search(p))
    if not source:
        return "n/a", "no source files changed"
    tests = [p for p in ctx.changed if _TEST.search(p)]
    return ("pass", f"tests changed: {', '.join(sorted(tests)[:5])}") if tests else _bad(source, "no test changed with")


def _added_lines_exclude(check: ProofCheck, ctx: ProofContext) -> Verdict:
    rx, only = re.compile(check.pattern or ""), re.compile(check.paths or "")
    files = {p: t for p, t in ctx.added.items() if only.search(p)}
    bad = [f"{p}: '{m.group(0)[:60]}'" for p, t in sorted(files.items()) if (m := rx.search(t))]
    return _all_ok(len(files), "changed files", bad, "forbidden text added")


def _files_contain(check: ProofCheck, ctx: ProofContext) -> Verdict:
    rx, only = re.compile(check.pattern or "", re.M), re.compile(check.paths or "")
    files = [p for p in sorted(ctx.added) if only.search(p)]
    bad = [p for p in files if not rx.search(_read(ctx.root, p))]
    return _all_ok(len(files), "files", bad, "required text missing")


def _markdown_links_resolve(_: ProofCheck, ctx: ProofContext) -> Verdict:
    total = 0
    bad: list[str] = []
    for rel in sorted(p for p in ctx.added if p.endswith((".md", ".mdx"))):
        for target in _MD_LINK.findall(_read(ctx.root, rel)):
            link = target.split("#", 1)[0]
            if not link or "://" in link or link.startswith("mailto:"):
                continue
            total += 1
            base = ctx.root if link.startswith("/") else (ctx.root / rel).parent
            if not (base / link.lstrip("/")).exists():
                bad.append(f"{rel} -> {target}")
    return _all_ok(total, "relative links", bad, "broken")


def _no_secrets(_: ProofCheck, ctx: ProofContext) -> Verdict:
    places = {"output": json.dumps(ctx.output, default=str), **ctx.added}
    bad = [name for name, text in places.items() if _SECRETS.search(text)]
    return _bad(bad, "secret-shaped text in") if bad else ("pass", "no secret patterns found")


def _handoffs_allowed(_: ProofCheck, ctx: ProofContext) -> Verdict:
    targets = _strings(ctx, "handoffs[].to", [])
    return _all_ok(len(targets), "handoffs", [t for t in targets if t not in ctx.allowed_handoffs], "not allow-listed")


def _files_present(check: ProofCheck, ctx: ProofContext) -> Verdict:
    paths = (check.paths or "").split("|")
    bad = [p for p in paths if not (ctx.root / p).is_file()]
    return _all_ok(len(paths), "required files", bad, "missing")


def _code_files(root: Path) -> set[str]:
    found: set[str] = set()
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in _NOT_OURS]
        for name in names:
            rel = (Path(folder) / name).relative_to(root).as_posix()
            if _CODE.search(rel) and not _TEST.search(rel):
                found.add(rel)
    return found


def _under(path: str, folder: str) -> bool:
    folder = _norm(folder).rstrip("/")
    return folder in ("", ".") or path == folder or path.startswith(folder + "/")


def _source_files_listed(_: ProofCheck, ctx: ProofContext) -> Verdict:
    """A first baseline covers the whole repository; an update covers the code files that changed."""
    params = ctx.inputs.get("params", {})
    listed = {_norm(str(f)) for f in pluck(ctx.output, "modules[].files[]")}
    pending = [str(p) for p in pluck(ctx.output, "pending_modules[]")]
    code = _code_files(ctx.root)
    first = not params.get("since_commit")
    if first and code and not listed:
        return "fail", "no module was documented"
    wanted = code if first else code & {_norm(str(p)) for p in params.get("changed_files", [])}
    bad = sorted(p for p in wanted - listed if not any(_under(p, folder) for folder in pending))
    return _all_ok(len(wanted), "source files", bad, "in no documented or pending module")


def _symbols_documented(_: ProofCheck, ctx: ProofContext) -> Verdict:
    total = 0
    bad: list[str] = []
    for module in pluck(ctx.output, "modules[]"):
        document = _read(ctx.root, str(module.get("document", ""))).replace("\\_", "_")
        for symbol in module.get("symbols", []):
            source = _read(ctx.root, str(symbol.get("file", "")))
            for name in [str(symbol.get("name", "")), *map(str, symbol.get("methods", []))]:
                total += 1
                if name not in source:
                    bad.append(f"{name} is not in {symbol.get('file')}")
                elif name not in document:
                    bad.append(f"{name} is not in {module.get('document')}")
    return _all_ok(total, "symbols", bad, "undocumented or invented")


CHECKS: dict[str, Callable[[ProofCheck, ProofContext], Verdict]] = {
    "citations_fetched": _citations_fetched,
    "evidence_resolves": _evidence_resolves,
    "evidence_was_read": _evidence_was_read,
    "tool_called": _tool_called,
    "tool_not_called": _tool_not_called,
    "input_ref_fetched": _input_ref_fetched,
    "values_in_tool_results": _values_in_tool_results,
    "values_in_changed_files": _values_in_changed_files,
    "values_match": _values_match,
    "upstream_values_covered": _upstream_values_covered,
    "claims_match_writes": _claims_match_writes,
    "paths_exist": _paths_exist,
    "paths_in_diff": _paths_in_diff,
    "diff_only": _diff_only,
    "tests_with_source": _tests_with_source,
    "added_lines_exclude": _added_lines_exclude,
    "files_contain": _files_contain,
    "markdown_links_resolve": _markdown_links_resolve,
    "no_secrets": _no_secrets,
    "handoffs_allowed": _handoffs_allowed,
    "files_present": _files_present,
    "source_files_listed": _source_files_listed,
    "symbols_documented": _symbols_documented,
}


LEDGER_CHECKS = frozenset(
    {
        "citations_fetched",
        "evidence_was_read",
        "tool_called",
        "tool_not_called",
        "input_ref_fetched",
        "values_in_tool_results",
    }
)


def run_proof(proof: Proof, ctx: ProofContext) -> ProofReport:
    results: list[CheckResult] = []
    for check in proof.checks:
        status: Status
        evidence: str
        if not _applies(check.when, ctx):
            status, evidence = "n/a", "condition not met"
        elif not ctx.has_ledger and check.type in LEDGER_CHECKS:
            status, evidence = "unverifiable", "needs the tool-call log that only the factory runtime records"
        else:
            status, evidence = CHECKS[check.type](check, ctx)
        result = CheckResult(id=check.id, status=status, evidence=evidence, layer=check.layer, cause=check.cause)
        results.append(result)
    unverifiable = list(proof.unverifiable)
    unverifiable += [f"{r.id}: {r.evidence}" for r in results if r.status == "unverifiable"]
    return ProofReport(passed=all(r.status != "fail" for r in results), checks=results, unverifiable=unverifiable)
