"""LLM provider abstraction.

Internal message format follows the Anthropic Messages shape (role + content blocks), which maps
cleanly onto tool-use loops. Models are addressed by *tier* (planner / worker / fast) so a run
can route expensive reasoning to a frontier model and bulk work to a cheaper one.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from typing import Any, Literal, Protocol, cast

from pydantic import BaseModel, Field

from sdlc_factory.core.errors import LLMProviderError
from sdlc_factory.observability.tracing import get_metrics, tracer

Tier = Literal["planner", "worker", "fast"]


class ToolSpec(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any]


class LLMResponse(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    stop_reason: str = "end_turn"
    input_tokens: int = 0
    output_tokens: int = 0
    # vendor's raw items for this turn, replayed verbatim by that vendor's provider (never set for Anthropic)
    provider_items: list[dict[str, Any]] = Field(default_factory=list)

    def assistant_message(self) -> dict[str, Any]:
        content: list[dict[str, Any]] = []
        if self.text:
            content.append({"type": "text", "text": self.text})
        content += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in self.tool_calls]
        message: dict[str, Any] = {"role": "assistant", "content": content}
        if self.provider_items:
            message["provider_items"] = self.provider_items
        return message


class LLMProvider(Protocol):
    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: Sequence[ToolSpec],
        tier: Tier,
        tag: str,
    ) -> LLMResponse: ...


class AnthropicProvider:
    """Claude via the official ``anthropic`` SDK. Model IDs are configuration, never code."""

    def __init__(self, models: dict[str, str] | None = None, *, max_tokens: int = 16_000) -> None:
        try:
            import anthropic  # noqa: PLC0415 - optional extra
        except ImportError as exc:  # pragma: no cover
            raise LLMProviderError("pip install 'sdlc-factory[anthropic]'") from exc
        self._client = anthropic.AsyncAnthropic(max_retries=4)  # SDK handles 429/5xx backoff
        self._errors = anthropic.APIError
        self.models = {
            "planner": os.getenv("FACTORY_MODEL_PLANNER", "claude-opus-5-5"),
            "worker": os.getenv("FACTORY_MODEL_WORKER", "claude-sonnet-5-5"),
            "fast": os.getenv("FACTORY_MODEL_FAST", "claude-haiku-5-5"),
            **(models or {}),
        }
        self.max_tokens = max_tokens

    async def complete(
        self, *, system: str, messages: list[dict[str, Any]], tools: Sequence[ToolSpec], tier: Tier, tag: str
    ) -> LLMResponse:
        model = self.models[tier]
        with tracer().start_as_current_span("llm.complete", attributes={"llm.model": model, "factory.tag": tag}):
            try:
                resp = await self._client.messages.create(
                    model=model,
                    max_tokens=self.max_tokens,
                    system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                    messages=cast(Any, messages),
                    tools=cast(Any, [t.model_dump() for t in tools]),
                )
            except self._errors as exc:
                raise LLMProviderError(f"{model}: {exc}") from exc
        text = "".join(b.text for b in resp.content if b.type == "text")
        calls = [ToolCall(id=b.id, name=b.name, arguments=dict(b.input)) for b in resp.content if b.type == "tool_use"]
        m = get_metrics()
        m.llm_tokens.add(resp.usage.input_tokens, {"dir": "in", "model": model})
        m.llm_tokens.add(resp.usage.output_tokens, {"dir": "out", "model": model})
        return LLMResponse(
            text=text,
            tool_calls=calls,
            stop_reason=resp.stop_reason or "end_turn",
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
        )


Script = Callable[[str, list[dict[str, Any]], Sequence[ToolSpec]], LLMResponse]


class ScriptedProvider:
    """Deterministic provider for tests and offline demos: per-tag queue of responses or callables."""

    def __init__(self, scripts: dict[str, list[LLMResponse | Script]]) -> None:
        self._scripts = {k: list(v) for k, v in scripts.items()}
        self.calls: list[tuple[str, int]] = []

    async def complete(
        self, *, system: str, messages: list[dict[str, Any]], tools: Sequence[ToolSpec], tier: Tier, tag: str
    ) -> LLMResponse:
        queue = self._scripts.get(tag)
        if not queue:
            raise LLMProviderError(f"no scripted response left for '{tag}'")
        item = queue.pop(0)
        self.calls.append((tag, len(messages)))
        return item(system, messages, tools) if callable(item) else item
