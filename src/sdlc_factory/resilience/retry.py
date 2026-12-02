"""Retry with exponential backoff and full jitter (AWS architecture-blog style).

Only exceptions that declare themselves ``retryable`` (or match ``retry_on``) are retried.
Non-idempotent operations must not be wrapped here (see ``MCPGateway`` which only retries
read-level or idempotent tool calls).
"""

from __future__ import annotations

import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from sdlc_factory.core.errors import FactoryError
from sdlc_factory.observability.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    max_attempts: int = 4
    base_delay_s: float = 0.25
    max_delay_s: float = 8.0
    retry_on: tuple[type[BaseException], ...] = field(default=(TimeoutError, ConnectionError))

    def delay_for(self, attempt: int, rng: random.Random | None = None) -> float:
        """Full jitter: sleep = U(0, min(cap, base * 2**attempt))."""
        cap = min(self.max_delay_s, self.base_delay_s * (2**attempt))
        return (rng or random).uniform(0, cap)

    def is_retryable(self, exc: BaseException) -> bool:
        if isinstance(exc, FactoryError):
            return exc.retryable
        return isinstance(exc, self.retry_on)


async def retry_async[T](
    fn: Callable[[], Awaitable[T]],
    *,
    policy: RetryPolicy,
    op_name: str,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    attempt = 0
    while True:
        try:
            return await fn()
        except Exception as exc:
            attempt += 1
            if attempt >= policy.max_attempts or not policy.is_retryable(exc):
                raise
            delay = policy.delay_for(attempt)
            log.warning("retrying", op=op_name, attempt=attempt, delay_s=round(delay, 3), error=repr(exc))
            await sleep(delay)
