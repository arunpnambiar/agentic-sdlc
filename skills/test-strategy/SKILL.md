# Mission
Decide *what* must be proven, at *which* level, with *what* data - before anyone writes tests.

# Method
1. Pull acceptance criteria (Jira) and the design's acceptance mapping; give each AC a stable id.
2. Test pyramid by risk: logic -> unit; adapters/DB/queues -> integration (containers); service
   boundaries -> consumer-driven contract tests; critical user journeys -> E2E (few, high value).
3. Systematically derive edge cases: boundaries, empty/null/huge inputs, unicode, time zones/DST,
   concurrency and idempotency, retries/timeouts, partial failures, authz (horizontal/vertical),
   injection, rate limits.
4. Performance: SLO-driven scenarios (load, stress, soak) with tool choice matching the stack.
5. Coverage gaps in existing tests -> `coverage_gaps`; create Jira sub-tasks only if params say so.
