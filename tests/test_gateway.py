from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from sdlc_factory.core.errors import ApprovalRejectedError, GuardViolationError, PolicyDeniedError
from sdlc_factory.mcp.approvals import StaticBroker
from sdlc_factory.mcp.config import MCPConfig, ServerConfig
from sdlc_factory.mcp.gateway import CallContext, MCPGateway
from sdlc_factory.mcp.policy import PolicyDoc, PolicyEngine, PolicyRule


def data(res):
    return res.structured if res.structured is not None else json.loads(res.text)


CTX = CallContext(run_id="r1", step_id="s1", skill_id="devsecops")


def fake_github() -> MCPServer:
    srv = MCPServer("fake-gh")

    @srv.tool(annotations=ToolAnnotations(read_only_hint=True))
    def get_issue(number: int) -> dict:
        return {"number": number, "title": "Bug"}

    @srv.tool()
    def create_pull_request(title: str, head: str, base: str) -> dict:
        return {"number": 42, "url": "https://github.com/acme/app/pull/42"}

    @srv.tool()
    def merge_pull_request(number: int) -> str:
        return "merged"

    @srv.tool(annotations=ToolAnnotations(read_only_hint=True))
    def execute_sql(sql: str) -> list:
        return [{"n": 1}]

    @srv.tool(annotations=ToolAnnotations(read_only_hint=True))
    def explode() -> str:
        raise ToolError("upstream said no")

    return srv


def policy(env: str = "dev") -> PolicyEngine:
    return PolicyEngine(
        PolicyDoc(
            environment=env,
            rules=[
                PolicyRule(id="deny-merge", server="gh", tool="merge_*", level="deny"),
                PolicyRule(id="pr", server="gh", tool="create_pull_request", level="write", skills=["devsecops"]),
                PolicyRule(id="sql", server="gh", tool="execute_sql", level="read", guards=["sql_read_only"]),
                PolicyRule(id="read", server="gh", tool="*", level="read"),
            ],
        )
    )


def gateway(broker: StaticBroker, env: str = "dev") -> MCPGateway:
    return MCPGateway(MCPConfig(servers={}), policy(env), broker, local_servers={"gh": fake_github()})


async def test_read_runs_without_approval() -> None:
    broker = StaticBroker()
    async with gateway(broker) as gw:
        res = await gw.call_tool("gh__get_issue", {"number": 7}, CTX)
    assert not res.is_error and data(res) == {"number": 7, "title": "Bug"}
    assert broker.seen == []
    assert 'trust="untrusted"' in res.as_untrusted_block()


async def test_write_requires_human_and_rejection_blocks() -> None:
    broker = StaticBroker()  # approves nothing
    async with gateway(broker) as gw:
        with pytest.raises(ApprovalRejectedError):
            await gw.call_tool("gh__create_pull_request", {"title": "t", "head": "factory/x", "base": "main"}, CTX)
    assert broker.seen[0].tool == "create_pull_request" and broker.seen[0].level == "WRITE"


async def test_write_executes_after_approval() -> None:
    async with gateway(StaticBroker({"gh:create_pull_request"})) as gw:
        res = await gw.call_tool("gh__create_pull_request", {"title": "t", "head": "factory/x", "base": "main"}, CTX)
    assert data(res)["number"] == 42


async def test_deny_and_skill_scoping_and_guards() -> None:
    async with gateway(StaticBroker({"gh:*"})) as gw:
        with pytest.raises(PolicyDeniedError):
            await gw.call_tool("gh__merge_pull_request", {"number": 1}, CTX)
        with pytest.raises(PolicyDeniedError):
            await gw.call_tool(
                "gh__create_pull_request",
                {"title": "t", "head": "h", "base": "b"},
                CallContext(run_id="r", skill_id="code-generation"),
            )
        with pytest.raises(GuardViolationError):
            await gw.call_tool("gh__execute_sql", {"sql": "delete from users"}, CTX)
        ok = await gw.call_tool("gh__execute_sql", {"sql": "select 1"}, CTX)
        assert not ok.is_error


async def test_tool_errors_are_returned_not_raised() -> None:
    async with gateway(StaticBroker()) as gw:
        res = await gw.call_tool("gh__explode", {}, CTX)
    assert res.is_error and "upstream said no" in res.text


async def test_real_stdio_transport_and_degradation() -> None:
    fixture = Path(__file__).parent / "fixtures" / "stdio_server.py"
    cfg = MCPConfig(
        servers={"jira": ServerConfig(type="stdio", command=sys.executable, args=[str(fixture)])},
        disabled={"figma": "missing env var FIGMA_OAUTH_TOKEN"},
    )
    pol = PolicyEngine(PolicyDoc(rules=[PolicyRule(id="r", server="jira", tool="get_*", level="read")]))
    async with MCPGateway(cfg, pol, StaticBroker()) as gw:
        tools = await gw.list_tools(["jira", "figma"])  # figma unavailable -> skipped, not fatal
        assert {t.qualified_name for t in tools} == {"jira__get_issue", "jira__create_issue"}
        res = await gw.call_tool("jira__get_issue", {"key": "PROJ-1"}, CTX)
        assert data(res)["acceptance_criteria"] == ["AC1", "AC2"]
        with pytest.raises(ApprovalRejectedError):  # unclassified tool -> default WRITE -> HITL
            await gw.call_tool("jira__create_issue", {"summary": "x"}, CTX)
