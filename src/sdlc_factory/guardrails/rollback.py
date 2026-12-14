"""Per-run isolated git worktree with checkpoint / rollback.

* Each run works on ``factory/<run_id>`` in its own worktree: the user's checkout is never touched.
* Before every code-writing step a checkpoint commit is taken; refinements build on top of it,
  and a step that ultimately fails is rolled back to that checkpoint so later steps start clean.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from sdlc_factory.core.errors import FactoryError

_GIT_ID = ["-c", "user.name=sdlc-factory", "-c", "user.email=sdlc-factory@localhost", "-c", "commit.gpgsign=false"]


class GitError(FactoryError):
    code = "GIT_FAILED"


async def _git(cwd: Path, *args: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        "git", *_GIT_ID, *args, cwd=str(cwd), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {err.decode().strip()[:500]}")
    return out.decode().strip()


async def rev_parse(repo: Path, ref: str) -> str:
    return await _git(repo, "rev-parse", ref)


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


class GitWorkspace:
    def __init__(self, path: Path, branch: str, base_sha: str) -> None:
        self.path, self.branch, self.base_sha = path, branch, base_sha

    @classmethod
    async def open_or_create(cls, repo: Path, run_id: str, base_ref: str, worktrees_dir: Path) -> GitWorkspace:
        repo, target = await asyncio.to_thread(lambda: (repo.resolve(), (worktrees_dir / run_id).resolve()))
        branch = f"factory/{run_id}"
        if not await asyncio.to_thread(target.exists):
            await asyncio.to_thread(worktrees_dir.mkdir, parents=True, exist_ok=True)
            await _git(repo, "worktree", "add", "-b", branch, str(target), base_ref)
        base = (
            await _git(target, "merge-base", "HEAD", base_ref)
            if base_ref != "HEAD"
            else await _git(repo, "rev-parse", base_ref)
        )
        return cls(target, branch, base)

    async def checkpoint(self, label: str) -> str:
        await _git(self.path, "add", "-A")
        await _git(self.path, "commit", "--no-verify", "--allow-empty", "-q", "-m", f"factory: {label}")
        return await _git(self.path, "rev-parse", "HEAD")

    async def rollback(self, sha: str) -> None:
        await _git(self.path, "reset", "--hard", "-q", sha)
        await _git(self.path, "clean", "-fdq")

    async def changed_files(self, since: str) -> set[str]:
        tracked = await _git(self.path, "diff", "--name-only", since)
        untracked = await _git(self.path, "ls-files", "--others", "--exclude-standard")
        return {p for p in (tracked + "\n" + untracked).splitlines() if p.strip()}

    async def added_text(self, since: str, paths: set[str]) -> dict[str, str]:
        """Per file, only the text added since ``since`` (the whole file when it is new)."""
        untracked = set((await _git(self.path, "ls-files", "--others", "--exclude-standard")).splitlines())
        added: dict[str, str] = {}
        for rel in sorted(paths):
            if rel in untracked:
                added[rel] = await asyncio.to_thread(_read_text, self.path / rel)
                continue
            diff = await _git(self.path, "diff", "-U0", "--no-color", "--no-ext-diff", since, "--", rel)
            lines = [ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
            added[rel] = "\n".join(lines)
        return added

    async def diff_stat(self) -> str:
        return await _git(self.path, "diff", "--stat", self.base_sha, "HEAD")
