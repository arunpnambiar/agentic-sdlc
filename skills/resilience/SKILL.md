## Purpose
Make failure a designed behaviour, not an accident.

## When to use this
A change adds outbound calls, queues or persistence that need error handling and protection.

## Inputs
- The changed code paths and their dependencies.

## Steps
1. Read the changed paths and the existing error handling.
2. Define typed domain, application and infrastructure errors; map them once at the boundary without leaking internals.
3. Give every outbound call a timeout.
4. Add retries with exponential backoff, full jitter and a budget; a circuit breaker per dependency; bulkheads for expensive pools.
5. For messaging, make consumers idempotent and handle poison messages with a dead-letter queue.
6. Use the stack's established resilience library, verified with docs, and test each policy.

## Decisions
- If an operation is not idempotent or the error is not retryable, then do not retry it.
- If the product allows a degraded response, then provide a fallback.
- If you catch an error, then handle it, translate it or re-raise it.

## Definition of done
Each dependency has a timeout and a tested policy, and the error taxonomy matches the code.

## Edge cases
- Calls with side effects and unknown outcome: require an idempotency key before any retry.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Just retry" | Retrying a non-idempotent call duplicates its effect. |
| "The default timeout is fine" | Many clients wait forever by default. |

## Red flags
- Retries stacked in several layers.
- A fallback that hides failure.
