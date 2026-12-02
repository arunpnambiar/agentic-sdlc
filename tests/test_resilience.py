from __future__ import annotations

import pytest

from sdlc_factory.core.errors import CircuitOpenError, MCPTransportError, PolicyDeniedError
from sdlc_factory.resilience.circuit_breaker import BreakerState, CircuitBreaker
from sdlc_factory.resilience.retry import RetryPolicy, retry_async


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


async def _boom() -> None:
    raise MCPTransportError("down")


async def test_breaker_opens_half_opens_and_closes() -> None:
    clock = Clock()
    cb = CircuitBreaker("figma", failure_threshold=2, reset_timeout_s=10, clock=clock)
    for _ in range(2):
        with pytest.raises(MCPTransportError):
            await cb.call(_boom)
    assert cb.state is BreakerState.OPEN
    with pytest.raises(CircuitOpenError):
        await cb.call(_boom)
    clock.t = 11
    assert cb.state is BreakerState.HALF_OPEN

    async def ok() -> str:
        return "ok"

    assert await cb.call(ok) == "ok"
    assert cb.state is BreakerState.CLOSED


async def test_business_errors_do_not_trip_breaker() -> None:
    cb = CircuitBreaker("gh", failure_threshold=1)

    async def denied() -> None:
        raise PolicyDeniedError("no")

    with pytest.raises(PolicyDeniedError):
        await cb.call(denied)
    assert cb.state is BreakerState.CLOSED


async def test_retry_only_retryable_with_backoff() -> None:
    calls, sleeps = [], []

    async def flaky() -> str:
        calls.append(1)
        if len(calls) < 3:
            raise MCPTransportError("blip")
        return "done"

    async def fake_sleep(s: float) -> None:
        sleeps.append(s)

    policy = RetryPolicy(max_attempts=4, base_delay_s=0.1, max_delay_s=1)
    assert await retry_async(flaky, policy=policy, op_name="t", sleep=fake_sleep) == "done"
    assert len(calls) == 3 and len(sleeps) == 2 and all(0 <= s <= 1 for s in sleeps)

    async def fatal() -> None:
        raise PolicyDeniedError("never retried")

    with pytest.raises(PolicyDeniedError):
        await retry_async(fatal, policy=policy, op_name="t", sleep=fake_sleep)
    assert len(sleeps) == 2
