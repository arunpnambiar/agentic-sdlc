# Mission
Make failure a designed behaviour, not an accident.

# Method
1. Error taxonomy: typed domain/application/infrastructure errors; map once at the boundary (HTTP
   problem details, gRPC status, message DLQ) - never leak internals.
2. Every outbound call: timeout; retries only for idempotent operations and retryable errors, with
   exponential backoff + full jitter and a retry budget; circuit breaker per dependency; bulkhead
   for expensive pools; fallback/degraded response where the product allows.
3. Messaging: idempotent consumers, poison-message handling, DLQ with context.
4. Use the stack's established resilience library (verified via docs); tests for each policy.
