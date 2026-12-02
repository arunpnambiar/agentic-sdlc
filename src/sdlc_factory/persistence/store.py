"""State persistence with compare-and-swap semantics.

``SQLiteStateStore`` is the single-node default. For horizontal scale, implement the same
protocol on Postgres (``UPDATE ... WHERE run_id=$1 AND version=$2``) and run N stateless
workers; with MCP 2026-07-28 there is no transport session to pin a run to a replica.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sdlc_factory.core.errors import FactoryError
from sdlc_factory.core.state import RunState
from sdlc_factory.mcp.approvals import ApprovalDecision, ApprovalRequest


class ConcurrentModificationError(FactoryError):
    code = "STATE_CONFLICT"
    retryable = True


class StateStore(Protocol):
    async def load(self, run_id: str) -> RunState | None: ...
    async def save(self, state: RunState) -> RunState: ...
    async def put_approval(self, req: ApprovalRequest) -> None: ...
    async def get_approval_decision(self, request_id: str) -> ApprovalDecision | None: ...
    async def decide_approval(self, decision: ApprovalDecision) -> None: ...


class InMemoryStateStore:
    def __init__(self) -> None:
        self._runs: dict[str, str] = {}
        self._approvals: dict[str, ApprovalRequest] = {}
        self._decisions: dict[str, ApprovalDecision] = {}
        self._lock = asyncio.Lock()

    async def load(self, run_id: str) -> RunState | None:
        raw = self._runs.get(run_id)
        return RunState.model_validate_json(raw) if raw else None

    async def save(self, state: RunState) -> RunState:
        async with self._lock:
            current = self._runs.get(state.run_id)
            cur_version = RunState.model_validate_json(current).version if current else 0
            if current and cur_version != state.version:
                raise ConcurrentModificationError(f"run {state.run_id}: version {state.version} != {cur_version}")
            new = state.model_copy(update={"version": state.version + 1, "updated_at": datetime.now(UTC)})
            self._runs[state.run_id] = new.model_dump_json()
            return new

    async def put_approval(self, req: ApprovalRequest) -> None:
        self._approvals[req.id] = req

    async def get_approval_decision(self, request_id: str) -> ApprovalDecision | None:
        return self._decisions.get(request_id)

    async def decide_approval(self, decision: ApprovalDecision) -> None:
        self._decisions[decision.request_id] = decision


class SQLiteStateStore:
    _DDL = """
    CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, version INTEGER NOT NULL, status TEXT NOT NULL,
                                     body TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS approvals (id TEXT PRIMARY KEY, run_id TEXT NOT NULL, body TEXT NOT NULL,
                                          decision TEXT);
    CREATE INDEX IF NOT EXISTS runs_status ON runs(status);
    """

    def __init__(self, path: str | Path) -> None:
        self._path = str(path)
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as c:
            c.executescript(self._DDL)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    async def load(self, run_id: str) -> RunState | None:
        def q() -> str | None:
            with self._connect() as c:
                row = c.execute("SELECT body FROM runs WHERE run_id=?", (run_id,)).fetchone()
                return row[0] if row else None

        raw = await asyncio.to_thread(q)
        return RunState.model_validate_json(raw) if raw else None

    async def save(self, state: RunState) -> RunState:
        new = state.model_copy(update={"version": state.version + 1, "updated_at": datetime.now(UTC)})
        body = new.model_dump_json()

        def tx() -> int:
            with self._connect() as c:
                if state.version == 0:
                    cur = c.execute(
                        "INSERT OR IGNORE INTO runs VALUES (?,?,?,?,?)",
                        (new.run_id, new.version, new.status, body, new.updated_at.isoformat()),
                    )
                else:
                    cur = c.execute(
                        "UPDATE runs SET version=?, status=?, body=?, updated_at=? WHERE run_id=? AND version=?",
                        (new.version, new.status, body, new.updated_at.isoformat(), new.run_id, state.version),
                    )
                return cur.rowcount

        if await asyncio.to_thread(tx) != 1:
            raise ConcurrentModificationError(f"run {state.run_id} was modified concurrently")
        return new

    async def put_approval(self, req: ApprovalRequest) -> None:
        def tx() -> None:
            with self._connect() as c:
                c.execute(
                    "INSERT OR REPLACE INTO approvals(id, run_id, body) VALUES (?,?,?)",
                    (req.id, req.run_id, req.model_dump_json()),
                )

        await asyncio.to_thread(tx)

    async def get_approval_decision(self, request_id: str) -> ApprovalDecision | None:
        def q() -> str | None:
            with self._connect() as c:
                row = c.execute("SELECT decision FROM approvals WHERE id=?", (request_id,)).fetchone()
                return row[0] if row and row[0] else None

        raw = await asyncio.to_thread(q)
        return ApprovalDecision.model_validate(json.loads(raw)) if raw else None

    async def decide_approval(self, decision: ApprovalDecision) -> None:
        def tx() -> None:
            with self._connect() as c:
                c.execute(
                    "UPDATE approvals SET decision=? WHERE id=?", (decision.model_dump_json(), decision.request_id)
                )

        await asyncio.to_thread(tx)
