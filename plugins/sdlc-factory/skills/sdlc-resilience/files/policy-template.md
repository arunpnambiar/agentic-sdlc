# Dependency policy
- target: [dependency]
- timeout_ms: [value]
- retry: [attempts, backoff, jitter, retryable errors] (idempotent only)
- circuit_breaker: [threshold, reset]
- fallback: [degraded behaviour or none]
