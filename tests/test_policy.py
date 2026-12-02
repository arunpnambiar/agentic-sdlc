from __future__ import annotations

from pathlib import Path

import pytest
from mcp.types import ToolAnnotations

from sdlc_factory.core.errors import GuardViolationError
from sdlc_factory.mcp.policy import AccessLevel, PolicyEngine, guard_sql_read_only

HOME = Path(__file__).resolve().parents[1]


@pytest.fixture
def policy() -> PolicyEngine:
    return PolicyEngine.load(HOME / "config/policy.yaml")


def test_read_vs_write_vs_deny(policy: PolicyEngine) -> None:
    assert policy.classify("github-read", "get_file_contents").level is AccessLevel.READ
    d = policy.classify("github-write", "create_pull_request", skill_id="devsecops")
    assert d.level is AccessLevel.WRITE and d.requires_approval
    assert policy.classify("github-write", "create_pull_request", skill_id="code-generation").level is AccessLevel.DENY
    assert policy.classify("github-write", "merge_pull_request", skill_id="devsecops").level is AccessLevel.DENY
    assert policy.classify("figma", "get_design_context").level is AccessLevel.READ
    assert policy.classify("figma", "generate_figma_design").level is AccessLevel.DENY


def test_auto_approval_depends_on_environment(policy: PolicyEngine) -> None:
    assert not policy.classify("playwright", "browser_click", skill_id="playwright-automation").requires_approval
    prod = PolicyEngine(policy.doc, environment="production")
    assert prod.classify("playwright", "browser_click", skill_id="playwright-automation").requires_approval


def test_annotations_only_tighten(policy: PolicyEngine) -> None:
    # explicit READ rule + server claims destructive -> escalated
    d = policy.classify("github-read", "get_file_contents", annotations=ToolAnnotations(destructive_hint=True))
    assert d.level is AccessLevel.DESTRUCTIVE and d.requires_approval
    # unknown server claiming read-only is NOT trusted -> default WRITE + approval
    d = policy.classify("random-server", "drop_everything", annotations=ToolAnnotations(read_only_hint=True))
    assert d.level is AccessLevel.WRITE and d.requires_approval
    # trusted server (context7) readOnlyHint honoured when no rule matches
    assert (
        policy.classify("context7", "anything", annotations=ToolAnnotations(read_only_hint=True)).level
        is AccessLevel.READ
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM orders WHERE id = 1",
        "with x as (select 1) select * from x",
        "EXPLAIN ANALYZE SELECT 1",
        "select 'drop table users' as harmless_literal",
    ],
)
def test_sql_guard_allows_reads(sql: str) -> None:
    guard_sql_read_only({"sql": sql})


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "select 1; drop table users",
        "WITH d AS (DELETE FROM t RETURNING *) SELECT * FROM d",
        "/* sneaky */ UPDATE t SET a=1",
        "select pg_terminate_backend(1); vacuum full",
    ],
)
def test_sql_guard_blocks_writes(sql: str) -> None:
    with pytest.raises(GuardViolationError):
        guard_sql_read_only({"sql": sql})


def test_protected_branch_guard(policy: PolicyEngine) -> None:
    d = policy.classify("github-write", "push_files", skill_id="devsecops")
    with pytest.raises(GuardViolationError):
        policy.enforce_guards(d, {"branch": "main", "files": []})
    policy.enforce_guards(d, {"branch": "factory/abc123", "files": []})
