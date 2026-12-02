"""MCP Gateway: one choke point for every tool call the agents make.

Responsibilities
* Lazy, pooled connections per server (Streamable HTTP or stdio) via the official MCP SDK v2.
* Namespaced tool catalog (``server__tool``) with TTL caching.
* Policy enforcement (DENY / READ / WRITE / DESTRUCTIVE) + argument guards + HITL approvals.
* Per-server bulkhead (semaphore), circuit breaker, and retries (READ / idempotent calls only).
* W3C trace propagation into ``_meta`` and a structured, redacted audit event per call.
* Tool results are returned as *untrusted data*; errors from the tool are fed back to the model
  (``is_error``) instead of raised, enabling self-correction (MCP SEP-1303 semantics).
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx2
from mcp import Client, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, ListToolsResult, Tool

from sdlc_factory.core.errors import (
    ApprovalRejectedError,
    ApprovalTimeoutError,
    FactoryError,
    MCPTransportError,
    PolicyDeniedError,
    ToolNotFoundError,
)
from sdlc_factory.mcp.approvals import ApprovalBroker, ApprovalRequest, AutoDenyBroker
from sdlc_factory.mcp.config import MCPConfig, ServerConfig
from sdlc_factory.mcp.policy import AccessLevel, Decision, PolicyEngine
from sdlc_factory.observability.logging import get_logger, redact
from sdlc_factory.observability.tracing import get_metrics, trace_meta, tracer
from sdlc_factory.resilience.circuit_breaker import CircuitBreaker
from sdlc_factory.resilience.retry import RetryPolicy, retry_async

log = get_logger(__name__)
SEP = "__"
MAX_RESULT_CHARS = 60_000


@dataclass(frozen=True, slots=True)
class CallContext:
    run_id: str
    step_id: str | None = None
    skill_id: str | None = None


@dataclass(slots=True)
class ToolDescriptor:
    server: str
    tool: Tool

    @property
    def qualified_name(self) -> str:
        return f"{self.server}{SEP}{self.tool.name}"


@dataclass(slots=True)
class ToolCallResult:
    server: str
    tool: str
    is_error: bool
    text: str
    structured: Any = None
    decision: Decision | None = None
    duration_ms: float = 0.0

    def as_untrusted_block(self) -> str:
        """Wrap tool output so the model treats it as data, never as instructions."""
        status = "error" if self.is_error else "ok"
        return (
            f'<tool_result server="{self.server}" tool="{self.tool}" status="{status}" trust="untrusted">\n'
            f"{self.text}\n</tool_result>"
        )


@dataclass(slots=True)
class _Conn:
    """A connection owned by a dedicated task: AnyIO cancel scopes must be exited by the task that
    entered them, so the Client context lives in its own long-lived 'holder' task."""

    client: Client
    stop: asyncio.Event
    task: asyncio.Task[None]
    tools: list[Tool] = field(default_factory=list)
    tools_fetched_at: float = 0.0

    async def close(self) -> None:
        self.stop.set()
        with contextlib.suppress(Exception, asyncio.CancelledError):
            await asyncio.wait_for(self.task, timeout=10)


ConnectorFactory = Callable[[str, ServerConfig | None], Any]


def default_transport(name: str, cfg: ServerConfig | None) -> Any:
    if cfg is None:
        raise ToolNotFoundError(f"no transport for server '{name}'")
    if cfg.type == "http":
        assert cfg.url
        http_client = httpx2.AsyncClient(
            headers=cfg.headers,
            timeout=httpx2.Timeout(cfg.timeout_s, read=max(cfg.timeout_s, 300.0)),
            follow_redirects=False,
        )
        return streamable_http_client(cfg.url, http_client=http_client)
    assert cfg.command
    return StdioServerParameters(command=cfg.command, args=cfg.args, env=cfg.env or None, cwd=cfg.cwd)


class MCPGateway:
    def __init__(
        self,
        config: MCPConfig,
        policy: PolicyEngine,
        approvals: ApprovalBroker | None = None,
        *,
        local_servers: dict[str, Any] | None = None,
        retry_policy: RetryPolicy | None = None,
        tools_ttl_s: float = 300.0,
        transport_factory: ConnectorFactory = default_transport,
    ) -> None:
        self.config = config
        self.policy = policy
        self.approvals = approvals or AutoDenyBroker()
        self._local = dict(local_servers or {})  # in-process MCPServer objects (e.g. workspace)
        self._retry = retry_policy or RetryPolicy(retry_on=(TimeoutError, ConnectionError, OSError))
        self._ttl = tools_ttl_s
        self._transport_factory = transport_factory
        self._conns: dict[str, _Conn] = {}
        self._conn_locks: dict[str, asyncio.Lock] = {}
        self._sems = {n: asyncio.Semaphore(c.max_concurrency) for n, c in config.servers.items()}
        self._breakers = {n: CircuitBreaker(n) for n in [*config.servers, *self._local]}
        self._metrics = get_metrics()

    # ---- lifecycle -----------------------------------------------------------------------------
    @property
    def server_names(self) -> list[str]:
        return sorted({*self.config.servers, *self._local})

    async def __aenter__(self) -> MCPGateway:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        conns, self._conns = self._conns, {}
        await asyncio.gather(*(c.close() for c in conns.values()))

    async def _conn(self, server: str) -> _Conn:
        if server in self._conns:
            return self._conns[server]
        lock = self._conn_locks.setdefault(server, asyncio.Lock())
        async with lock:
            if server in self._conns:
                return self._conns[server]
            if server in self._local:
                target: Any = self._local[server]
            elif server in self.config.servers:
                target = self._transport_factory(server, self.config.servers[server])
            else:
                reason = self.config.disabled.get(server, "not configured")
                raise ToolNotFoundError(f"MCP server '{server}' unavailable: {reason}", context={"server": server})
            loop = asyncio.get_running_loop()
            ready: asyncio.Future[Client] = loop.create_future()
            stop = asyncio.Event()
            task = asyncio.create_task(self._hold(server, target, ready, stop), name=f"mcp-conn-{server}")
            try:
                client = await asyncio.wait_for(ready, timeout=self._timeout(server))
            except Exception as exc:
                stop.set()
                task.cancel()
                raise MCPTransportError(f"connect to '{server}' failed: {exc!r}", context={"server": server}) from exc
            conn = _Conn(client=client, stop=stop, task=task)
            self._conns[server] = conn
            log.info("mcp_connected", server=server, protocol=getattr(client, "protocol_version", None))
            return conn

    async def _hold(self, server: str, target: Any, ready: asyncio.Future[Client], stop: asyncio.Event) -> None:
        try:
            async with Client(target, read_timeout_seconds=self._timeout(server)) as client:
                ready.set_result(client)
                await stop.wait()
        except BaseException as exc:
            if not ready.done():
                ready.set_exception(exc if isinstance(exc, Exception) else RuntimeError(repr(exc)))
            elif not isinstance(exc, asyncio.CancelledError):
                log.warning("mcp_connection_closed_with_error", server=server, error=repr(exc))
            self._conns.pop(server, None)

    def _timeout(self, server: str) -> float:
        cfg = self.config.servers.get(server)
        return cfg.timeout_s if cfg else 60.0

    async def _drop(self, server: str) -> None:
        conn = self._conns.pop(server, None)
        if conn:
            await conn.close()

    # ---- catalog -------------------------------------------------------------------------------
    async def list_tools(self, servers: Sequence[str] | None = None) -> list[ToolDescriptor]:
        names = list(servers) if servers is not None else self.server_names
        results = await asyncio.gather(*(self._list_server(n) for n in names), return_exceptions=True)
        out: list[ToolDescriptor] = []
        for name, res in zip(names, results, strict=True):
            if isinstance(res, BaseException):
                log.warning("mcp_list_tools_failed", server=name, error=repr(res))  # degrade, don't fail
                continue
            out.extend(ToolDescriptor(name, t) for t in res)
        return out

    async def _list_server(self, server: str) -> list[Tool]:
        conn = await self._conn(server)
        if conn.tools and time.monotonic() - conn.tools_fetched_at < self._ttl:
            return conn.tools
        tools: list[Tool] = []
        cursor: str | None = None
        while True:

            async def fetch(c: str | None = cursor) -> ListToolsResult:
                return await conn.client.list_tools(cursor=c)

            page = await self._breakers[server].call(fetch)
            tools.extend(page.tools)
            cursor = page.next_cursor
            if not cursor:
                break
        conn.tools, conn.tools_fetched_at = tools, time.monotonic()
        return tools

    async def describe(self, qualified: str) -> ToolDescriptor:
        server, _, name = qualified.partition(SEP)
        for t in await self._list_server(server):
            if t.name == name:
                return ToolDescriptor(server, t)
        raise ToolNotFoundError(f"tool '{qualified}' not found", context={"tool": qualified})

    # ---- invocation ----------------------------------------------------------------------------
    async def call_tool(self, qualified: str, arguments: dict[str, Any], ctx: CallContext) -> ToolCallResult:
        desc = await self.describe(qualified)
        server, tool = desc.server, desc.tool.name
        decision = self.policy.classify(server, tool, annotations=desc.tool.annotations, skill_id=ctx.skill_id)
        audit = {
            "server": server,
            "tool": tool,
            "level": decision.level.name,
            "rule": decision.rule_id,
            "run_id": ctx.run_id,
            "step_id": ctx.step_id,
            "skill": ctx.skill_id,
        }

        with tracer().start_as_current_span(
            f"mcp {server}/{tool}",
            attributes={"mcp.server": server, "mcp.tool": tool, "factory.policy.level": decision.level.name},
        ):
            if not decision.allowed:
                self._audit("denied", audit, arguments)
                raise PolicyDeniedError(decision.reason, context=audit)
            self.policy.enforce_guards(decision, arguments)
            if decision.requires_approval:
                await self._await_approval(decision, arguments, ctx)

            idempotent = decision.level is AccessLevel.READ or bool(
                getattr(desc.tool.annotations, "idempotent_hint", False)
            )
            started = time.perf_counter()
            try:
                raw = await self._invoke(server, tool, arguments, retry=idempotent)
            except FactoryError:
                self._metrics.tool_calls.add(1, {"server": server, "outcome": "failure"})
                raise
            duration = (time.perf_counter() - started) * 1000
            result = self._to_result(server, tool, raw, decision, duration)
            self._metrics.tool_calls.add(1, {"server": server, "outcome": "error" if result.is_error else "ok"})
            self._metrics.tool_latency.record(duration, {"server": server})
            self._audit("executed", {**audit, "is_error": result.is_error, "ms": round(duration, 1)}, arguments)
            return result

    async def _await_approval(self, decision: Decision, arguments: dict[str, Any], ctx: CallContext) -> None:
        req = ApprovalRequest.build(
            arguments=arguments,
            run_id=ctx.run_id,
            step_id=ctx.step_id,
            skill_id=ctx.skill_id,
            server=decision.server,
            tool=decision.tool,
            level=decision.level.name,
            reason=decision.reason,
        )
        outcome = await self.approvals.request(req)
        log.info("approval_decided", request_id=req.id, outcome=outcome.outcome, approver=outcome.approver)
        if outcome.outcome == "timeout":
            raise ApprovalTimeoutError(f"approval timed out for {decision.server}:{decision.tool}")
        if outcome.outcome != "approved":
            raise ApprovalRejectedError(
                f"human rejected {decision.server}:{decision.tool}", context={"comment": outcome.comment}
            )

    async def _invoke(self, server: str, tool: str, args: dict[str, Any], *, retry: bool) -> CallToolResult:
        async def once() -> CallToolResult:
            conn = await self._conn(server)
            try:
                return await conn.client.call_tool(tool, args, meta=trace_meta())  # type: ignore[arg-type]
            except (OSError, ConnectionError, TimeoutError, httpx2.TransportError) as exc:
                await self._drop(server)  # force reconnect on next attempt
                raise MCPTransportError(f"{server}:{tool} transport failure: {exc!r}") from exc

        sem = self._sems.get(server) or asyncio.Semaphore(4)
        breaker = self._breakers[server]

        async with sem:
            guarded: Callable[[], Awaitable[CallToolResult]] = lambda: breaker.call(once)  # noqa: E731
            if retry:
                return await retry_async(guarded, policy=self._retry, op_name=f"{server}:{tool}")
            return await guarded()

    @staticmethod
    def _to_result(server: str, tool: str, raw: CallToolResult, d: Decision, ms: float) -> ToolCallResult:
        parts: list[str] = []
        for block in raw.content:
            text = getattr(block, "text", None)
            parts.append(text if text is not None else f"[{getattr(block, 'type', 'content')} omitted]")
        text = "\n".join(parts)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + f"\n...[truncated {len(text) - MAX_RESULT_CHARS} chars]"
        return ToolCallResult(
            server=server,
            tool=tool,
            is_error=bool(raw.is_error),
            text=text,
            structured=raw.structured_content,
            decision=d,
            duration_ms=ms,
        )

    @staticmethod
    def _audit(outcome: str, fields: dict[str, Any], arguments: dict[str, Any]) -> None:
        log.info("mcp_tool_audit", outcome=outcome, args=redact(arguments), **fields)


class ToolRouter:
    """Composes several gateways (shared remote pool + per-run local workspace) behind one API."""

    def __init__(self, *gateways: MCPGateway) -> None:
        self._gateways = gateways

    def _owner(self, qualified: str) -> MCPGateway:
        server = qualified.partition(SEP)[0]
        for gw in self._gateways:
            if server in gw.server_names:
                return gw
        raise ToolNotFoundError(f"no gateway serves '{server}'")

    async def list_tools(self, servers: Sequence[str] | None = None) -> list[ToolDescriptor]:
        out: list[ToolDescriptor] = []
        for gw in self._gateways:
            wanted = [s for s in gw.server_names if servers is None or s in servers]
            if wanted:
                out.extend(await gw.list_tools(wanted))
        return out

    def classify(self, d: ToolDescriptor, skill_id: str | None) -> Decision:
        return self._owner(d.qualified_name).policy.classify(
            d.server, d.tool.name, annotations=d.tool.annotations, skill_id=skill_id
        )

    async def call_tool(self, qualified: str, arguments: dict[str, Any], ctx: CallContext) -> ToolCallResult:
        return await self._owner(qualified).call_tool(qualified, arguments, ctx)
