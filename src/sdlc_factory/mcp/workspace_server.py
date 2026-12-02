"""In-process MCP server exposing the run's isolated git worktree to skills.

Local edits are cheap and reversible (every step is checkpointed by ``GitCheckpointer``), so
they are WRITE-level with auto-approval in dev. Anything that leaves the machine (push, PR,
Jira transition) goes through a remote MCP server and the HITL gate.
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

MAX_READ_BYTES = 200_000
SKIP_DIRS = {
    ".git",
    "node_modules",
    "target",
    "build",
    "dist",
    ".venv",
    "venv",
    "__pycache__",
    ".gradle",
    ".idea",
    ".next",
    "vendor",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "coverage",
}
DENY_GLOBS = ("*.pem", "*.key", "*.p12", "*.jks", ".env", ".env.*", "id_rsa*", "*.kdbx")


def _resolve(root: Path, rel: str) -> Path:
    p = (root / rel).resolve()
    if not p.is_relative_to(root):
        raise ToolError(f"sandbox: path escapes workspace: {rel}")
    if any(fnmatch.fnmatch(p.name, g) for g in DENY_GLOBS):
        raise ToolError(f"sandbox: access to secret-bearing file denied: {rel}")
    if ".git" in p.relative_to(root).parts:
        raise ToolError("sandbox: direct .git access denied")
    return p


def build_workspace_server(root: Path, *, changed: set[str] | None = None) -> MCPServer:
    """``changed`` (if given) collects relative paths written by skills for verification gates."""
    root = root.resolve()
    srv = MCPServer("workspace", instructions="Isolated git worktree for the current run.")
    ro = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    rw = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

    @srv.tool(annotations=ro)
    def list_files(path: str = ".", pattern: str = "*", max_results: int = 500) -> list[str]:
        """List files (relative paths) under `path` matching a glob `pattern`, skipping build/vendor dirs."""
        base = _resolve(root, path)
        out: list[str] = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for f in sorted(filenames):
                rel = str((Path(dirpath) / f).relative_to(root))
                if fnmatch.fnmatch(f, pattern) or fnmatch.fnmatch(rel, pattern):
                    out.append(rel)
                    if len(out) >= max_results:
                        return out
        return out

    @srv.tool(annotations=ro)
    def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> str:
        """Read a UTF-8 text file (optionally a 1-based inclusive line range)."""
        p = _resolve(root, path)
        if not p.is_file():
            raise ToolError(f"not a file: {path}")
        data = p.read_bytes()[:MAX_READ_BYTES].decode("utf-8", errors="replace")
        lines = data.splitlines()
        sl = max(1, start_line)
        el = len(lines) if end_line is None else min(end_line, len(lines))
        return "\n".join(f"{i}: {lines[i - 1]}" for i in range(sl, el + 1))

    @srv.tool(annotations=ro)
    def search_text(regex: str, path: str = ".", max_results: int = 200) -> list[str]:
        """Search files for a regex; returns `path:line: text` hits."""
        rx = re.compile(regex)
        hits: list[str] = []
        for rel in list_files(path, "*", 20_000):
            p = root / rel
            try:
                for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                    if rx.search(line):
                        hits.append(f"{rel}:{n}: {line.strip()[:240]}")
                        if len(hits) >= max_results:
                            return hits
            except (UnicodeDecodeError, OSError):
                continue
        return hits

    @srv.tool(annotations=rw)
    def write_file(path: str, content: str) -> str:
        """Create or overwrite a text file inside the workspace."""
        p = _resolve(root, path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        if changed is not None:
            changed.add(str(p.relative_to(root)))
        return f"wrote {len(content)} chars to {path}"

    @srv.tool(annotations=rw)
    def replace_in_file(path: str, old: str, new: str) -> str:
        """Replace exactly one occurrence of `old` with `new` (fails if 0 or >1 matches)."""
        p = _resolve(root, path)
        text = p.read_text(encoding="utf-8")
        count = text.count(old)
        if count != 1:
            raise ToolError(f"expected exactly 1 match of `old`, found {count}")
        p.write_text(text.replace(old, new, 1), encoding="utf-8")
        if changed is not None:
            changed.add(str(p.relative_to(root)))
        return "ok"

    return srv
