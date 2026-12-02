"""Static anti-hallucination checks: cheap, deterministic, run *before* expensive build gates.

1. Syntax     - generated Python parses (other languages: the compile/typecheck gate).
2. Imports    - every non-relative import resolves to stdlib, a local module, or a *declared*
                dependency. Undeclared imports are the #1 symptom of invented packages.
3. Citations  - every ``doc_citations[].library_id`` was actually fetched in this run
                (EvidenceLedger), so "according to the docs" can't be fabricated.
4. Claims     - files the model *claims* to have changed really changed (and vice versa).
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

from sdlc_factory.skills.runtime import EvidenceLedger
from sdlc_factory.stack.detector import Component

# distribution name -> import name, where they differ
PY_IMPORT_ALIASES = {
    "pyyaml": "yaml",
    "beautifulsoup4": "bs4",
    "pillow": "PIL",
    "scikit-learn": "sklearn",
    "python-dateutil": "dateutil",
    "opentelemetry-api": "opentelemetry",
    "opentelemetry-sdk": "opentelemetry",
    "protobuf": "google",
    "python-dotenv": "dotenv",
    "psycopg2-binary": "psycopg2",
    "psycopg": "psycopg",
    "attrs": "attr",
    "pyjwt": "jwt",
    "python-multipart": "multipart",
    "typing-extensions": "typing_extensions",
    "mcp": "mcp",
    "httpx2": "httpx2",
    "uvicorn": "uvicorn",
    "pytest-asyncio": "pytest_asyncio",
}
NODE_BUILTINS = {
    "fs",
    "path",
    "http",
    "https",
    "url",
    "crypto",
    "os",
    "util",
    "stream",
    "events",
    "child_process",
    "zlib",
    "buffer",
    "assert",
    "net",
    "tls",
    "dns",
    "readline",
    "worker_threads",
    "perf_hooks",
    "timers",
    "querystring",
    "string_decoder",
    "async_hooks",
    "module",
    "process",
    "test",
}
_JS_IMPORT = re.compile(
    r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|require\s*\(\s*|^\s*import\s+)['"]([^'"]+)['"]""", re.M
)


def python_findings(root: Path, files: list[str], component: Component) -> list[str]:
    findings: list[str] = []
    declared = {PY_IMPORT_ALIASES.get(d, d.replace("-", "_")).lower() for d in component.dependencies}
    comp_root = root / component.path
    local = {p.stem for p in comp_root.glob("*.py")} | {p.name for p in comp_root.iterdir() if p.is_dir()}
    src = comp_root / "src"
    if src.is_dir():
        local |= {p.name for p in src.iterdir()} | {p.stem for p in src.glob("*.py")}
    for rel in files:
        if not rel.endswith(".py"):
            continue
        try:
            tree = ast.parse((root / rel).read_text(encoding="utf-8"), filename=rel)
        except SyntaxError as e:
            findings.append(f"{rel}:{e.lineno}: syntax error: {e.msg}")
            continue
        for node in ast.walk(tree):
            mods: list[str] = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods = [node.module]
            for mod in mods:
                top = mod.split(".")[0]
                if top in sys.stdlib_module_names or top in local or top.lower() in declared or top == "__future__":
                    continue
                findings.append(
                    f"{rel}:{getattr(node, 'lineno', 0)}: import '{top}' is not stdlib, local, or a declared "
                    f"dependency - declare it in the manifest or remove it (possible invented package)"
                )
    return findings


def js_findings(root: Path, files: list[str], component: Component) -> list[str]:
    findings: list[str] = []
    declared = set(component.dependencies)
    for rel in files:
        if not rel.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")):
            continue
        text = (root / rel).read_text(encoding="utf-8")
        for spec in _JS_IMPORT.findall(text):
            if spec.startswith((".", "/", "@/", "~/", "#")) or spec.startswith("node:"):
                continue
            parts = spec.split("/")
            pkg = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
            if pkg in NODE_BUILTINS or pkg in declared or f"@types/{pkg}" in declared:
                continue
            findings.append(f"{rel}: import '{pkg}' is not a declared dependency (possible invented package)")
    return findings


def citation_findings(output: dict[str, Any], ledger: EvidenceLedger) -> list[str]:
    findings = []
    for c in output.get("doc_citations", []) or []:
        lib = str(c.get("library_id", "")).rstrip("/")
        if lib and lib not in ledger.library_ids:
            findings.append(f"citation '{lib}' was not fetched in this run - fetch it via docs tools or drop it")
    if output.get("new_dependencies") and not output.get("doc_citations"):
        findings.append("new dependencies introduced without any doc_citations grounding their APIs/versions")
    return findings


def claim_findings(output: dict[str, Any], actual_changed: set[str]) -> list[str]:
    claimed = {f.get("path") if isinstance(f, dict) else f for f in output.get("files_changed", []) or []}
    claimed.discard(None)
    phantom = sorted(str(c) for c in claimed if c not in actual_changed)
    return [f"claimed change to '{p}' but the file was not modified" for p in phantom]


_EVIDENCE = re.compile(r"^([^\s:]+):(\d+)(?:-(\d+))?$")


def evidence_findings(output: Any, root: Path, *, _key: str = "") -> list[str]:
    """Every ``evidence`` reference (``path:line[-end]``) must point at a real file and real lines."""
    findings: list[str] = []
    if isinstance(output, dict):
        for k, v in output.items():
            findings += evidence_findings(v, root, _key=k)
    elif isinstance(output, list):
        for item in output:
            if _key == "evidence" and isinstance(item, str) and (m := _EVIDENCE.match(item)):
                p = (root / m.group(1)).resolve()
                if not p.is_relative_to(root.resolve()) or not p.is_file():
                    findings.append(f"evidence '{item}': file does not exist")
                    continue
                n_lines = sum(1 for _ in p.open("rb"))
                last = int(m.group(3) or m.group(2))
                if last > n_lines:
                    findings.append(f"evidence '{item}': file has only {n_lines} lines")
            else:
                findings += evidence_findings(item, root, _key=_key)
    return findings


def manifest_snapshot(root: Path, component: Component) -> str:
    """Compact JSON of declared deps, for inclusion in refine feedback."""
    return json.dumps(sorted(component.dependencies)[:200])
