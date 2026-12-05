"""Vendor neutrality: provider selection and wire formats, skill export, and proof outside the runtime."""

from __future__ import annotations

import json
from pathlib import Path

import httpx2
import pytest
import yaml

from conftest import git_init, write
from sdlc_factory.integrations.export import TOOL_DIRS, export_skills
from sdlc_factory.integrations.prove import prove
from sdlc_factory.llm.http_providers import (
    ChatCompletionsProvider,
    OpenAIResponsesProvider,
    provider_name,
    provider_problem,
)
from sdlc_factory.llm.provider import ToolSpec

TOOL = ToolSpec(name="read", description="d", input_schema={"type": "object"})
MODELS = {"planner": "m", "worker": "m", "fast": "m"}
USER = {"role": "user", "content": [{"type": "text", "text": "go"}]}


def result_for(call_id: str) -> dict:
    return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id, "content": "ok"}]}


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({"ANTHROPIC_API_KEY": "k"}, "anthropic"),
        ({"OPENAI_API_KEY": "k"}, "openai"),
        ({"GEMINI_API_KEY": "k"}, "gemini"),
        ({"FACTORY_BASE_URL": "http://localhost:1"}, "compatible"),
        ({"ANTHROPIC_API_KEY": "k", "FACTORY_PROVIDER": "gemini"}, "gemini"),
        ({}, None),
    ],
)
def test_provider_is_inferred_from_environment(env: dict[str, str], expected: str | None) -> None:
    assert provider_name(env) == expected


def test_non_anthropic_providers_need_a_model_name() -> None:
    assert "FACTORY_MODEL" in str(provider_problem({"OPENAI_API_KEY": "k"}))
    assert provider_problem({"OPENAI_API_KEY": "k", "FACTORY_MODEL": "m"}) is None


async def test_chat_completions_replays_vendor_fields() -> None:
    seen: list[dict] = []
    call = {"id": "c1", "type": "function", "function": {"name": "read", "arguments": "{}"}, "extra_content": "sig"}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json={"choices": [{"message": {"role": "assistant", "tool_calls": [call]}}]})

    llm = ChatCompletionsProvider(
        base_url="https://x.test/v1", api_key="k", models=MODELS, transport=httpx2.MockTransport(handler)
    )
    first = await llm.complete(system="s", messages=[USER], tools=[TOOL], tier="worker", tag="t")
    assert first.tool_calls[0].name == "read"
    history = [USER, first.assistant_message(), result_for("c1")]
    await llm.complete(system="s", messages=history, tools=[TOOL], tier="worker", tag="t")
    sent = seen[1]["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "tool"]
    assert sent[2]["tool_calls"][0]["extra_content"] == "sig"


async def test_openai_responses_replays_every_output_item() -> None:
    seen: list[dict] = []
    output = [
        {"type": "reasoning", "id": "rs_1", "encrypted_content": "x", "summary": []},
        {"type": "function_call", "call_id": "c1", "name": "read", "arguments": '{"a": 1}'},
    ]

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(json.loads(request.content))
        return httpx2.Response(200, json={"output": output, "status": "completed"})

    llm = OpenAIResponsesProvider(
        base_url="https://x.test/v1", api_key="k", models=MODELS, transport=httpx2.MockTransport(handler)
    )
    first = await llm.complete(system="s", messages=[USER], tools=[TOOL], tier="worker", tag="t")
    assert first.tool_calls[0].arguments == {"a": 1}
    history = [USER, first.assistant_message(), result_for("c1")]
    await llm.complete(system="s", messages=history, tools=[TOOL], tier="worker", tag="t")
    assert seen[1]["input"][1:3] == output
    assert seen[1]["input"][3] == {"type": "function_call_output", "call_id": "c1", "output": "ok"}


def test_export_writes_valid_skills_and_keeps_agents_md(tmp_path: Path, registry) -> None:
    write(tmp_path, {"AGENTS.md": "# Mine\n\nKeep this.\n"})
    export_skills(registry, tmp_path, sorted(TOOL_DIRS))
    export_skills(registry, tmp_path, sorted(TOOL_DIRS))  # idempotent
    for folder in set(TOOL_DIRS.values()):
        text = (tmp_path / folder / "sdlc-code-generation" / "SKILL.md").read_text(encoding="utf-8")
        front = yaml.safe_load(text.split("---")[1])
        assert front["name"] == "sdlc-code-generation" and 0 < len(front["description"]) <= 1024
    agents = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "Keep this." in agents and agents.count("sdlc-factory:start") == 1


def test_export_never_overwrites_a_handwritten_skill(tmp_path: Path, registry) -> None:
    write(tmp_path, {".agents/skills/sdlc-code-generation/SKILL.md": "mine"})
    with pytest.raises(ValueError, match="not generated"):
        export_skills(registry, tmp_path, ["codex"])
    assert not (tmp_path / "AGENTS.md").exists()


async def test_prove_never_passes_what_it_cannot_see(tmp_path: Path, registry) -> None:
    repo = git_init(write(tmp_path / "repo", {"app.py": "x = 1\n"}))
    output = {
        "summary": "s",
        "hotspots": [{"issue": "i", "impact": "low", "evidence": ["app.py:1"], "suggestion": "s"}],
        "measurement_plan": [],
        "open_questions": [],
    }
    write(repo, {".sdlc/out.json": json.dumps(output)})
    report = await prove(registry, "performance-analysis", repo, repo / ".sdlc/out.json", base="HEAD", params={})
    status = {c.id: c.status for c in report.checks}
    assert status["evidence-resolves"] == "pass"
    assert status["evidence-read"] == status["searched"] == "unverifiable"
