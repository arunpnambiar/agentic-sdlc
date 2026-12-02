"""Human-in-the-loop approval brokers.

The gateway never decides on its own to run a gated tool: it asks an ``ApprovalBroker``.
Production deployments use ``StoreBackedBroker`` (approval rows surfaced in a UI / Slack / Jira
comment and resolved by any replica), so a waiting run survives worker restarts.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import uuid
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from sdlc_factory.observability.logging import get_logger, redact

log = get_logger(__name__)


class ApprovalRequest(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    run_id: str
    step_id: str | None = None
    skill_id: str | None = None
    server: str
    tool: str
    level: str
    reason: str
    arguments_preview: dict[str, Any]
    arguments_digest: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @classmethod
    def build(cls, *, arguments: dict[str, Any], **kw: Any) -> ApprovalRequest:
        digest = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode()).hexdigest()
        return cls(arguments_preview=redact(arguments), arguments_digest=digest, **kw)


class ApprovalDecision(BaseModel):
    request_id: str
    outcome: Literal["approved", "rejected", "timeout"]
    approver: str | None = None
    comment: str | None = None
    decided_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ApprovalBroker(Protocol):
    async def request(self, req: ApprovalRequest) -> ApprovalDecision: ...


class AutoDenyBroker:
    """Default for unattended runs: every gated call is rejected and reported, never executed."""

    async def request(self, req: ApprovalRequest) -> ApprovalDecision:
        log.warning("approval_auto_denied", server=req.server, tool=req.tool, run_id=req.run_id)
        return ApprovalDecision(
            request_id=req.id, outcome="rejected", approver="auto-deny", comment="no approver attached to this run"
        )


class StaticBroker:
    """Deterministic broker for tests / CI dry-runs: approve only allow-listed ``server:tool`` pairs."""

    def __init__(self, allow: set[str] | None = None) -> None:
        self.allow = allow or set()
        self.seen: list[ApprovalRequest] = []

    async def request(self, req: ApprovalRequest) -> ApprovalDecision:
        self.seen.append(req)
        ok = f"{req.server}:{req.tool}" in self.allow or f"{req.server}:*" in self.allow
        return ApprovalDecision(request_id=req.id, outcome="approved" if ok else "rejected", approver="static")


class ConsoleBroker:
    """Interactive terminal approval (local developer mode)."""

    def __init__(self, timeout_s: float = 600.0) -> None:
        self.timeout_s = timeout_s

    async def request(self, req: ApprovalRequest) -> ApprovalDecision:
        prompt = (
            f"\n[APPROVAL REQUIRED] {req.level.upper()} {req.server}:{req.tool}\n"
            f"  skill={req.skill_id} step={req.step_id} reason={req.reason}\n"
            f"  args={json.dumps(req.arguments_preview, default=str)[:2000]}\n"
            f"Approve? [y/N]: "
        )

        def ask() -> str:
            sys.stderr.write(prompt)
            sys.stderr.flush()
            return sys.stdin.readline().strip().lower()

        try:
            answer = await asyncio.wait_for(asyncio.to_thread(ask), timeout=self.timeout_s)
        except TimeoutError:
            return ApprovalDecision(request_id=req.id, outcome="timeout")
        return ApprovalDecision(
            request_id=req.id, outcome="approved" if answer in {"y", "yes"} else "rejected", approver="console"
        )


class ApprovalStore(Protocol):
    async def put_approval(self, req: ApprovalRequest) -> None: ...
    async def get_approval_decision(self, request_id: str) -> ApprovalDecision | None: ...


class StoreBackedBroker:
    """Persists the request and polls for a decision written by an external UI/webhook."""

    def __init__(self, store: ApprovalStore, *, timeout_s: float = 3600.0, poll_s: float = 2.0) -> None:
        self.store, self.timeout_s, self.poll_s = store, timeout_s, poll_s

    async def request(self, req: ApprovalRequest) -> ApprovalDecision:
        await self.store.put_approval(req)
        log.info("approval_pending", request_id=req.id, server=req.server, tool=req.tool)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.timeout_s
        while loop.time() < deadline:
            decision = await self.store.get_approval_decision(req.id)
            if decision is not None:
                return decision
            await asyncio.sleep(self.poll_s)
        return ApprovalDecision(request_id=req.id, outcome="timeout")
