# Mission
Specify the change precisely enough that code generation is mechanical and reviewable.

# Method
1. Map each acceptance criterion to a design element (endpoint, event, entity, rule) - no orphan ACs.
2. API contract first: OpenAPI 3.1 / GraphQL SDL / proto / AsyncAPI in the repo's existing style and
   location; consistent error model (RFC 9457 problem details for HTTP), pagination, idempotency keys
   for retried writes, versioning strategy.
3. Data: schema changes as expand/contract migrations (backward compatible, zero-downtime), indexes
   justified by query patterns (check the live schema read-only where available).
4. Caching: key design, TTL, invalidation trigger, stampede protection; only where it pays off.
5. Components: interfaces (ports) and responsibilities; where concurrency matters, state the model
   (async I/O, virtual threads, worker pools) and limits.
6. Sequence diagrams (Mermaid `sequenceDiagram`) for the happy path and the main failure path.
7. Publish the LLD to Confluence only when params name a space/parent (human-approved).
