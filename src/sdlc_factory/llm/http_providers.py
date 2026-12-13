"""Non-Anthropic model providers over plain HTTP, plus provider selection.

* ``openai``     - OpenAI Responses API.
* ``gemini``     - Gemini's OpenAI-compatible Chat Completions endpoint.
* ``compatible`` - any other Chat Completions endpoint with tool calling (``FACTORY_BASE_URL``).

Each response's raw items are replayed verbatim on later turns, so vendor-specific state (reasoning
items, thought signatures) survives without this module having to understand it.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping, Sequence
from typing import Any

import httpx2

from sdlc_factory.core.errors import LLMProviderError
from sdlc_factory.llm.provider import AnthropicProvider, LLMProvider, LLMResponse, Tier, ToolCall, ToolSpec
from sdlc_factory.observability.tracing import get_metrics, tracer
from sdlc_factory.resilience.retry import RetryPolicy, retry_async

TIERS: tuple[Tier, ...] = ("planner", "worker", "fast")
BASE_URLS = {"openai": "https://api.openai.com/v1", "gemini": "https://generativelanguage.googleapis.com/v1beta/openai"}
KEY_VARS = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY"}
PROVIDERS = ("anthropic", "openai", "gemini", "compatible")
_RETRY = RetryPolicy(max_attempts=5, base_delay_s=1.0, max_delay_s=30.0)


def _arguments(raw: Any) -> dict[str, Any]:
    """Tool arguments arrive as a JSON string; bad JSON is surfaced so schema validation bounces it."""
    try:
        value = json.loads(raw or "{}")
    except (TypeError, json.JSONDecodeError):
        return {"_invalid_json": str(raw)[:500]}
    return value if isinstance(value, dict) else {"_invalid_json": str(raw)[:500]}


def _result_text(block: dict[str, Any]) -> str:
    content = block.get("content", "")
    text = content if isinstance(content, str) else json.dumps(content, default=str)
    return f"ERROR: {text}" if block.get("is_error") else text


class _HTTPProvider:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        models: dict[str, str],
        transport: httpx2.AsyncBaseTransport | None = None,
        timeout_s: float = 600.0,
    ) -> None:
        if not base_url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
            raise LLMProviderError("model endpoints must use https (plain http only for loopback)")
        self.models = models
        self.base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._transport = transport
        self._timeout = timeout_s

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        async def once() -> dict[str, Any]:
            try:
                async with httpx2.AsyncClient(transport=self._transport, timeout=self._timeout) as client:
                    resp = await client.post(f"{self.base_url}{path}", json=body, headers=self._headers)
            except httpx2.HTTPError as exc:
                raise LLMProviderError(f"{body['model']}: {exc!r}") from exc
            if resp.status_code >= 400:
                err = LLMProviderError(f"{body['model']}: HTTP {resp.status_code}: {resp.text[:600]}")
                err.retryable = resp.status_code == 429 or resp.status_code >= 500
                raise err
            data: dict[str, Any] = resp.json()
            return data

        return await retry_async(once, policy=_RETRY, op_name="llm.http")

    @staticmethod
    def _count(model: str, tokens_in: int, tokens_out: int) -> None:
        metrics = get_metrics()
        metrics.llm_tokens.add(tokens_in, {"dir": "in", "model": model})
        metrics.llm_tokens.add(tokens_out, {"dir": "out", "model": model})


class OpenAIResponsesProvider(_HTTPProvider):
    @staticmethod
    def _input(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for message in messages:
            if message.get("provider_items"):
                items += message["provider_items"]
                continue
            for block in message["content"]:
                if block["type"] == "text":
                    items.append({"role": message["role"], "content": block["text"]})
                elif block["type"] == "tool_result":
                    output = _result_text(block)
                    items.append({"type": "function_call_output", "call_id": block["tool_use_id"], "output": output})
                elif block["type"] == "tool_use":
                    args = json.dumps(block["input"])
                    items.append(
                        {"type": "function_call", "call_id": block["id"], "name": block["name"], "arguments": args}
                    )
        return items

    async def complete(
        self, *, system: str, messages: list[dict[str, Any]], tools: Sequence[ToolSpec], tier: Tier, tag: str
    ) -> LLMResponse:
        model = self.models[tier]
        body = {
            "model": model,
            "instructions": system,
            "input": self._input(messages),
            "store": False,
            "tools": [
                {
                    "type": "function",
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                    "strict": False,  # tool schemas come from MCP servers and need not satisfy strict mode
                }
                for t in tools
            ],
        }
        with tracer().start_as_current_span("llm.complete", attributes={"llm.model": model, "factory.tag": tag}):
            data = await self._post("/responses", body)
        output: list[dict[str, Any]] = data.get("output") or []
        text = "".join(
            part.get("text", "")
            for item in output
            if item.get("type") == "message"
            for part in item.get("content") or []
            if part.get("type") == "output_text"
        )
        calls = [
            ToolCall(id=item["call_id"], name=item["name"], arguments=_arguments(item.get("arguments")))
            for item in output
            if item.get("type") == "function_call"
        ]
        usage = data.get("usage") or {}
        tokens_in, tokens_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
        self._count(model, tokens_in, tokens_out)
        return LLMResponse(
            text=text,
            tool_calls=calls,
            stop_reason=data.get("status") or "completed",
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            provider_items=output,
        )


class ChatCompletionsProvider(_HTTPProvider):
    @staticmethod
    def _messages(system: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for message in messages:
            if message.get("provider_items"):
                out += message["provider_items"]
                continue
            for block in message["content"]:
                if block["type"] == "text":
                    out.append({"role": message["role"], "content": block["text"]})
                elif block["type"] == "tool_result":
                    out.append({"role": "tool", "tool_call_id": block["tool_use_id"], "content": _result_text(block)})
        return out

    async def complete(
        self, *, system: str, messages: list[dict[str, Any]], tools: Sequence[ToolSpec], tier: Tier, tag: str
    ) -> LLMResponse:
        model = self.models[tier]
        body = {
            "model": model,
            "messages": self._messages(system, messages),
            "tools": [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.input_schema},
                }
                for t in tools
            ],
        }
        with tracer().start_as_current_span("llm.complete", attributes={"llm.model": model, "factory.tag": tag}):
            data = await self._post("/chat/completions", body)
        choices = data.get("choices") or []
        if not choices:
            raise LLMProviderError(f"{model}: response has no choices")
        raw = {k: v for k, v in (choices[0].get("message") or {}).items() if v is not None}
        raw.setdefault("role", "assistant")
        calls: list[ToolCall] = []
        for i, call in enumerate(raw.get("tool_calls") or []):
            call["id"] = call.get("id") or f"call_{len(messages)}_{i}"
            function = call.get("function") or {}
            arguments = _arguments(function.get("arguments"))
            calls.append(ToolCall(id=call["id"], name=function.get("name", ""), arguments=arguments))
        usage = data.get("usage") or {}
        tokens_in, tokens_out = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        self._count(model, tokens_in, tokens_out)
        content = raw.get("content")
        return LLMResponse(
            text=content if isinstance(content, str) else "",
            tool_calls=calls,
            stop_reason=choices[0].get("finish_reason") or "stop",
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            provider_items=[raw],
        )


# ---- selection -----------------------------------------------------------------------------------
def provider_name(env: Mapping[str, str]) -> str | None:
    """``FACTORY_PROVIDER`` wins; otherwise infer from which endpoint or key is configured."""
    if explicit := env.get("FACTORY_PROVIDER"):
        return explicit
    if env.get("FACTORY_BASE_URL"):
        return "compatible"
    return next((name for name, var in KEY_VARS.items() if env.get(var)), None)


def _models(env: Mapping[str, str]) -> dict[str, str]:
    chosen = {tier: env.get(f"FACTORY_MODEL_{tier.upper()}") or env.get("FACTORY_MODEL") for tier in TIERS}
    return {tier: model for tier, model in chosen.items() if model}


def provider_problem(env: Mapping[str, str]) -> str | None:
    """Why no provider can be built from this environment, or ``None`` when one can."""
    name = provider_name(env)
    if name is None:
        return f"set one of {', '.join(KEY_VARS.values())}, or FACTORY_BASE_URL for another endpoint"
    if name not in PROVIDERS:
        return f"FACTORY_PROVIDER must be one of: {', '.join(PROVIDERS)}"
    if name == "compatible" and not env.get("FACTORY_BASE_URL"):
        return "FACTORY_PROVIDER=compatible needs FACTORY_BASE_URL"
    if name in KEY_VARS and not env.get(KEY_VARS[name]):
        return f"set {KEY_VARS[name]}"
    if name != "anthropic" and len(_models(env)) < len(TIERS):
        return f"set FACTORY_MODEL to a '{name}' model that supports tool calling"
    return None


def create_provider(env: Mapping[str, str] | None = None) -> LLMProvider:
    env = os.environ if env is None else env
    if problem := provider_problem(env):
        raise LLMProviderError(problem)
    name = provider_name(env)
    models = _models(env)
    if name == "anthropic":
        return AnthropicProvider(models)
    base_url = env.get("FACTORY_BASE_URL") or BASE_URLS.get(name or "", "")
    key_var = KEY_VARS.get(name or "", "FACTORY_API_KEY")
    api_key = env.get(key_var, "")
    if name == "openai":
        return OpenAIResponsesProvider(base_url=base_url, api_key=api_key, models=models)
    return ChatCompletionsProvider(base_url=base_url, api_key=api_key, models=models)
