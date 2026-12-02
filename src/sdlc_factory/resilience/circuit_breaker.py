"""Async circuit breaker (CLOSED -> OPEN -> HALF_OPEN) with an injectable clock for testing.

One breaker per MCP server: a flapping Figma or Sentry endpoint degrades only the skills that
need it while the rest of the pipeline keeps running (graceful degradation).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from enum import StrEnum
from typing import TypeVar

from sdlc_factory.core.errors import CircuitOpenError, FactoryError
from sdlc_factory.observability.logging import get_logger

T = TypeVar("T")
log = get_logger(__name__)


class BreakerState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 5,
        reset_timeout_s: float = 30.0,
        half_open_max_calls: int = 1,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.name = name
        self._threshold = failure_threshold
        self._reset_timeout = reset_timeout_s
        self._half_open_max = half_open_max_calls
        self._clock = clock
        self._state = BreakerState.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._half_open_inflight = 0
        self._lock = asyncio.Lock()

    @property
    def state(self) -> BreakerState:
        if self._state is BreakerState.OPEN and self._clock() - self._opened_at >= self._reset_timeout:
            return BreakerState.HALF_OPEN
        return self._state

    async def call(self, fn: Callable[[], Awaitable[T]]) -> T:
        async with self._lock:
            state = self.state
            if state is BreakerState.OPEN:
                raise CircuitOpenError(f"circuit '{self.name}' is open", context={"server": self.name})
            if state is BreakerState.HALF_OPEN:
                if self._half_open_inflight >= self._half_open_max:
                    raise CircuitOpenError(f"circuit '{self.name}' is probing", context={"server": self.name})
                self._state = BreakerState.HALF_OPEN
                self._half_open_inflight += 1
        try:
            result = await fn()
        except Exception as exc:
            await self._on_failure(exc)
            raise
        await self._on_success()
        return result

    async def _on_success(self) -> None:
        async with self._lock:
            if self._state is BreakerState.HALF_OPEN:
                log.info("circuit_closed", breaker=self.name)
            self._state = BreakerState.CLOSED
            self._failures = 0
            self._half_open_inflight = 0

    async def _on_failure(self, exc: BaseException) -> None:
        # Only infrastructure failures trip the breaker; business errors (policy, tool errors) don't.
        if isinstance(exc, FactoryError) and not exc.retryable:
            async with self._lock:
                self._half_open_inflight = max(0, self._half_open_inflight - 1)
            return
        async with self._lock:
            self._failures += 1
            if self._state is BreakerState.HALF_OPEN or self._failures >= self._threshold:
                self._state = BreakerState.OPEN
                self._opened_at = self._clock()
                self._half_open_inflight = 0
                log.warning("circuit_opened", breaker=self.name, failures=self._failures, error=repr(exc))
