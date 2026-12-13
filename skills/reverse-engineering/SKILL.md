## Purpose
Produce an evidence-backed model of the existing system that later skills can rely on without re-reading the code.

## When to use this
A request needs to understand a repository: reverse engineer it, map it, find the blast radius of a change, or prepare a refactor, migration or upgrade.

## Inputs
- The detected target stack and the workspace (the run's git worktree).
- `task`: title, description, optional `jira_key` and `constraints`.

## Steps
1. Orient: `workspace.list_files` at the root and each component path. Read manifests, entrypoints (main classes, routers, `cmd/`), config, README and ADRs.
2. Contracts: locate OpenAPI/AsyncAPI/proto/GraphQL files, controllers, routers, message listeners and producers. Record each operation with its location.
3. Data model: read ORM entities and migrations. With a database MCP, confirm against the live schema using read-only metadata calls and note drift.
4. Dependency graph: imports and service-to-service calls, as a Mermaid `flowchart LR` of at most about 25 nodes.
5. Business rules: validation, pricing and eligibility logic, state machines, authorization. Give each one `evidence` as `path:line` or `path:start-end`.
6. Requirements context: if `task.jira_key` is set, read the issue and linked pages (read-only) and map acceptance criteria to code.
7. Risks and hotspots: EOL frameworks, missing tests, god classes, cyclic dependencies, N+1 queries, secrets in code.

## Decisions
- If `task.kind` is `migration` or `refactor`, add a strangler-fig migration plan with goal, steps, rollback and risk per phase.
- If you did not read it in this run, then put it in `open_questions` instead of claiming it.
- If a latest version is not stated by a docs tool, then do not claim one.
- If design or code is needed, then request a handoff instead of doing it yourself.

## Definition of done
Every component and business rule carries evidence from a file you read, and unknowns are listed in `open_questions`.

## Edge cases
- Large repository: prefer `search_text` with precise expressions over reading whole trees.
- Secrets or personal data found in code or databases: refer to the location only, never copy the value.
- Statements that modify data are never run.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The names tell me what it does" | Names drift; read the body. |
| "Skip the tests folder" | Tests often state the business rules. |

## Red flags
- Claims with no line reference.
- A diagram with components nobody read.
