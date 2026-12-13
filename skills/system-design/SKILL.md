## Purpose
Specify the change precisely enough that code generation is mechanical and reviewable.

## When to use this
A feature, refactor or migration needs a low-level design before code is written.

## Inputs
- Reverse-engineering and docs-research outputs.
- Acceptance criteria (Jira when connected); `params.confluence_space` to publish.

## Steps
1. Read the code the change touches.
2. Map each acceptance criterion to a design element (endpoint, event, entity, rule).
3. Write the API contract first, in the repository's style and location: consistent error model (RFC 9457 for HTTP), pagination, idempotency keys, versioning.
4. Design data changes as expand/contract migrations with indexes justified by query patterns.
5. Design caching only where it pays off: key, TTL, invalidation, stampede protection.
6. Define component interfaces and responsibilities, and the concurrency model where it matters.
7. Draw Mermaid sequence diagrams for the happy path and the main failure path.

## Decisions
- If a database is connected and the schema changes, then check the live schema read-only first.
- If `params.confluence_space` is not set, then publish nothing.
- If a library choice is not grounded, then request a docs-research handoff.

## Definition of done
No acceptance criterion is left without a design element, and every schema change names its migration.

## Edge cases
- No HTTP or messaging surface: use `api_spec.format: none`.
- Breaking change unavoidable: say so and describe the versioning plan.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Error handling is an implementation detail" | It decides the contract. |
| "Design as we code" | Data model mistakes are the costliest to undo. |

## Red flags
- Acceptance criteria with no mapping.
- Sequence diagrams with only the success path.
