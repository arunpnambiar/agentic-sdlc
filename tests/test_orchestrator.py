"""End-to-end: plan -> execute -> verify -> refine -> checkpoint/rollback, with a scripted LLM, a real git
worktree, the in-process workspace MCP server and the real Python convention gates (ruff + pytest)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from conftest import git_init, write
from sdlc_factory.core.orchestrator import Orchestrator, OrchestratorSettings
from sdlc_factory.core.planner import TemplatePlanner
from sdlc_factory.core.state import RunStatus, StepStatus, WorkRequest
from sdlc_factory.llm.provider import LLMResponse, ScriptedProvider, ToolCall
from sdlc_factory.mcp.approvals import StaticBroker
from sdlc_factory.mcp.config import MCPConfig
from sdlc_factory.mcp.gateway import MCPGateway
from sdlc_factory.mcp.policy import PolicyDoc, PolicyEngine
from sdlc_factory.persistence.store import SQLiteStateStore

PYPROJECT = """[project]
name = "demo"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = []

[dependency-groups]
dev = ["pytest>=9"]

[tool.pytest.ini_options]
pythonpath = ["src"]
"""
PRICING = "def total(prices: list[float]) -> float:\n    return round(sum(prices), 2)\n"
TEMPLATE = {
    "bugfix": [
        ("discover", "reverse-engineering", "Map pricing", []),
        ("implement", "code-generation", "Add discount support", ["discover"]),
    ]
}
RE_OUT = {
    "summary": "Single pricing module.",
    "components": [
        {
            "name": "pricing",
            "path": "src/demo/pricing.py",
            "responsibility": "totals",
            "evidence": ["src/demo/pricing.py:1-2"],
        }
    ],
    "dependency_graph_mermaid": "flowchart LR\n  pricing",
    "business_rules": [{"rule": "Totals are rounded to 2 decimals", "evidence": ["src/demo/pricing.py:2"]}],
    "risks": [],
    "open_questions": [],
}
BAD_IMPORT = "import fancy_discounts\n\n\ndef apply(total: float) -> float:\n    return fancy_discounts.apply(total)\n"
GOOD = (
    "def apply_discount(total: float, pct: float) -> float:\n    if not 0 <= pct <= 100:\n"
    '        raise ValueError("pct must be within [0, 100]")\n    return round(total * (1 - pct / 100), 2)\n'
)
TEST = (
    "import pytest\n\nfrom demo.discount import apply_discount\n\n\ndef test_apply() -> None:\n"
    "    assert apply_discount(200.0, 10) == 180.0\n\n\ndef test_rejects_bad_pct() -> None:\n"
    "    with pytest.raises(ValueError):\n        apply_discount(1.0, 120)\n"
)
CG_OUT = {
    "summary": "discount",
    "files_changed": [
        {"path": "src/demo/discount.py", "change": "added", "purpose": "discount rule"},
        {"path": "tests/test_discount.py", "change": "added", "purpose": "unit tests"},
    ],
    "design_decisions": [{"decision": "pure function", "principle": "SRP", "rationale": "no I/O"}],
    "tests_added": ["tests/test_discount.py"],
    "doc_citations": [],
    "open_questions": [],
}


def call(name: str, args: dict, i: str) -> LLMResponse:
    return LLMResponse(tool_calls=[ToolCall(id=i, name=name, arguments=args)])


def write_call(path: str, content: str, i: str) -> LLMResponse:
    return call("workspace__write_file", {"path": path, "content": content}, i)


def read_call(i: str) -> LLMResponse:
    return call("workspace__read_file", {"path": "src/demo/pricing.py"}, i)


def reverse_engineering_script() -> list:
    return [
        call("workspace__list_files", {}, "re1"),
        call("workspace__read_file", {"path": "src/demo/pricing.py"}, "re2"),
        call("submit_result", RE_OUT, "re3"),
    ]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = write(
        tmp_path / "repo",
        {
            "pyproject.toml": PYPROJECT,
            "src/demo/__init__.py": "",
            "src/demo/pricing.py": PRICING,
            "tests/test_pricing.py": "from demo.pricing import total\n\n\n"
            "def test_total() -> None:\n"
            "    assert total([1.005, 2]) == 3.0\n",
        },
    )
    return git_init(root)


def build(tmp_path: Path, registry, conventions, llm) -> tuple[Orchestrator, SQLiteStateStore]:
    store = SQLiteStateStore(tmp_path / "state" / "factory.db")
    shared = MCPGateway(MCPConfig(servers={}), PolicyEngine(PolicyDoc(rules=[])), StaticBroker())
    orch = Orchestrator(
        registry=registry,
        planner=TemplatePlanner(TEMPLATE),
        llm=llm,
        store=store,
        shared_gateway=shared,
        conventions=conventions,
        settings=OrchestratorSettings(
            worktrees_dir=tmp_path / "wt", require_plan_approval=False, require_baseline=False
        ),
    )
    return orch, store


async def test_verify_refine_loop_catches_invented_package(tmp_path: Path, repo: Path, registry, conventions) -> None:
    def refine(system, messages, tools):
        feedback = messages[0]["content"][0]["text"]
        assert "PREVIOUS ATTEMPT FAILED VERIFICATION" in feedback and "fancy_discounts" in feedback
        return write_call("src/demo/discount.py", GOOD, "c3")

    llm = ScriptedProvider(
        {
            "reverse-engineering": reverse_engineering_script(),
            "code-generation": [
                read_call("c0"),
                write_call("src/demo/discount.py", BAD_IMPORT, "c1"),  # attempt 1: hallucinated dependency
                call("submit_result", {**CG_OUT, "files_changed": CG_OUT["files_changed"][:1]}, "c2"),
                refine,  # attempt 2: fixed using feedback
                write_call("tests/test_discount.py", TEST, "c4"),
                call("submit_result", CG_OUT, "c5"),
            ],
        }
    )
    orch, store = build(tmp_path, registry, conventions, llm)
    state = await orch.start(WorkRequest(kind="bugfix", title="Add discount", repo_path=str(repo)))

    assert state.status is RunStatus.SUCCEEDED, state.errors
    impl = state.step("implement")
    assert [a.outcome for a in impl.attempts] == ["verification_failed", "succeeded"]
    assert impl.attempts[0].verification["gates"][0]["name"] == "grounding"
    assert impl.attempts[1].verification["proof"]["passed"]
    gates = {g["name"]: g["passed"] for g in impl.attempts[1].verification["gates"]}
    assert gates["grounding"] and gates["lint"] and gates["test"]
    wt = Path(state.workspace)
    assert (wt / "src/demo/discount.py").read_text() == GOOD
    assert not (repo / "src/demo/discount.py").exists()  # user's checkout untouched
    log = subprocess.run(["git", "log", "--format=%s"], cwd=wt, capture_output=True, text=True, check=True).stdout
    assert "factory: implement verified (attempt 2)" in log
    assert (await store.load(state.run_id)).status is RunStatus.SUCCEEDED  # durable


async def test_exhausted_refinements_roll_back(tmp_path: Path, repo: Path, registry, conventions) -> None:
    broken = [read_call("r0")]
    for n in range(4):  # max_refinements=3 -> 4 attempts
        broken += [
            write_call("src/demo/discount.py", "def broken(:\n", f"b{n}"),
            call("submit_result", {**CG_OUT, "files_changed": CG_OUT["files_changed"][:1]}, f"s{n}"),
        ]
    llm = ScriptedProvider({"reverse-engineering": reverse_engineering_script(), "code-generation": broken})
    orch, _ = build(tmp_path, registry, conventions, llm)
    state = await orch.start(WorkRequest(kind="bugfix", title="Add discount", repo_path=str(repo)))

    assert state.status is RunStatus.FAILED
    impl = state.step("implement")
    assert impl.status is StepStatus.FAILED and len(impl.attempts) == 4
    assert "syntax error" in impl.attempts[-1].verification["gates"][0]["output_tail"]
    assert not (Path(state.workspace) / "src/demo/discount.py").exists()  # rolled back to pre-step checkpoint


async def test_fabricated_evidence_is_rejected(tmp_path: Path, repo: Path, registry, conventions) -> None:
    fake = {**RE_OUT, "business_rules": [{"rule": "VIP gets 50% off", "evidence": ["src/demo/vip.py:10"]}]}
    llm = ScriptedProvider(
        {
            "reverse-engineering": [
                call("submit_result", fake, "f1"),
                call("submit_result", fake, "f2"),
            ]
        }
    )
    orch, _ = build(tmp_path, registry, conventions, llm)
    state = await orch.start(WorkRequest(kind="bugfix", title="x", repo_path=str(repo)))
    d = state.step("discover")
    assert d.status is StepStatus.FAILED and "does not exist" in str(d.attempts[0].verification)
    assert state.step("implement").status is StepStatus.SKIPPED


async def test_many_first_pass_proof_failures_stop_as_process_fault(
    tmp_path: Path, repo: Path, registry, conventions
) -> None:
    unread = {**RE_OUT, "business_rules": [{"rule": "r", "evidence": ["src/demo/pricing.py:1"]}]}
    llm = ScriptedProvider({"reverse-engineering": [call("submit_result", unread, "u1")]})
    orch, _ = build(tmp_path, registry, conventions, llm)
    state = await orch.start(WorkRequest(kind="bugfix", title="x", repo_path=str(repo)))
    step = state.step("discover")
    assert step.status is StepStatus.FAILED and [a.outcome for a in step.attempts] == ["process_fault"]
    assert step.attempts[0].error["code"] == "PROCESS_FAULT"


async def test_low_confidence_stack_pauses_for_human(tmp_path: Path, registry, conventions) -> None:
    repo = git_init(write(tmp_path / "blank", {"notes.txt": "todo"}))
    orch, _ = build(tmp_path, registry, conventions, ScriptedProvider({}))
    state = await orch.start(WorkRequest(kind="feature", title="x", repo_path=str(repo)))
    assert state.status is RunStatus.AWAITING_HUMAN and state.errors[0]["code"] == "LOW_STACK_CONFIDENCE"
