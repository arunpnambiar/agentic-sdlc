"""OpenTelemetry setup + W3C trace-context propagation into MCP request ``_meta``.

MCP spec 2026-07-28 (SEP-414) documents ``traceparent`` / ``tracestate`` / ``baggage`` as
``_meta`` keys, so a single trace spans orchestrator -> skill -> MCP server.
"""

from __future__ import annotations

import os
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry.propagate import inject
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

_CONFIGURED = False


def configure_tracing(service_name: str = "sdlc-factory") -> None:
    """Configure OTLP export when OTEL_EXPORTER_OTLP_ENDPOINT is set, console when FACTORY_TRACE_CONSOLE=1."""
    global _CONFIGURED  # noqa: PLW0603 - process-wide singleton by design
    if _CONFIGURED:
        return
    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import-not-found]  # noqa: PLC0415
                OTLPSpanExporter,
            )

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        except ImportError:  # pragma: no cover - optional extra
            pass
    if os.getenv("FACTORY_TRACE_CONSOLE") == "1":
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    _CONFIGURED = True


def tracer() -> trace.Tracer:
    return trace.get_tracer("sdlc_factory")


def meter() -> metrics.Meter:
    return metrics.get_meter("sdlc_factory")


def trace_meta() -> dict[str, Any]:
    """Current W3C trace context as a dict suitable for an MCP request ``_meta``."""
    carrier: dict[str, str] = {}
    inject(carrier)
    return dict(carrier)


class Metrics:
    """Lazily-created instruments (no-op unless a MeterProvider is configured)."""

    def __init__(self) -> None:
        m = meter()
        self.tool_calls = m.create_counter("factory.mcp.tool_calls", description="MCP tool calls by outcome")
        self.tool_latency = m.create_histogram("factory.mcp.tool_latency_ms", unit="ms")
        self.step_outcomes = m.create_counter("factory.step.outcomes", description="Plan step outcomes")
        self.refinements = m.create_counter("factory.step.refinements", description="Verify->refine loops")
        self.llm_tokens = m.create_counter("factory.llm.tokens", description="LLM tokens by direction")


_metrics: Metrics | None = None


def get_metrics() -> Metrics:
    global _metrics  # noqa: PLW0603
    if _metrics is None:
        _metrics = Metrics()
    return _metrics
