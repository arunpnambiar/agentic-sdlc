## Purpose
Decide what must be proven, at which level and with what data, before anyone writes tests.

## When to use this
A feature or bugfix needs a test plan, or a repository needs its coverage gaps found.

## Inputs
- Acceptance criteria (Jira when connected) and the design's acceptance mapping.
- `params.create_jira_subtasks` to file Jira sub-tasks.

## Steps
1. Read the existing tests and the code under test.
2. Give each acceptance criterion a stable id.
3. Place tests by risk: logic in unit; adapters, databases and queues in integration; service boundaries in contract; few critical journeys in E2E.
4. Derive edge cases systematically using the toolbox checklist.
5. For performance, define SLO-driven load, stress and soak scenarios with a tool that matches the stack.
6. Record gaps in existing tests in `coverage_gaps`.

## Decisions
- If `params.create_jira_subtasks` is not set, then create no Jira issues.
- If a criterion cannot be tested as written, then raise it in `open_questions`.

## Definition of done
Every criterion has at least one prioritised scenario at a named level, and coverage gaps are listed.

## Edge cases
- No acceptance criteria anywhere: derive them from the request and label them as assumptions.
- No existing tests: say so and start the pyramid at unit level.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Aim for full coverage" | Coverage counts lines run, not behaviour checked. |
| "End-to-end tests cover it" | They are slow and say little about where it broke. |

## Red flags
- Every case is a success case.
- No link from risk to test.
