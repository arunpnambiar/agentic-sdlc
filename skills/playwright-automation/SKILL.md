## Purpose
Produce reliable, maintainable, self-healing Playwright automation that proves the acceptance criteria.

## When to use this
A UI or HTTP surface needs E2E or API tests derived from a test plan.

## Inputs
- `upstream_outputs`: test-strategy scenarios with AC ids, changed UI or API surface, routes and contracts.
- `params.mode`: `ui` or `api`; `params.base_url` (local or preview only).

## Steps
1. Detect the test stack and reuse an existing Playwright project; otherwise scaffold the runner for the repository's toolchain, pinned to a version verified with docs tools.
2. In UI mode, drive the app with Playwright MCP: navigate, take a snapshot, derive locators from it, and check console and network errors.
3. Choose locators in this order: role with name, label or placeholder, test id, exact text, CSS last. Encapsulate them in page objects.
4. Synchronise with web-first assertions and auto-waiting only.
5. In API mode, use the request fixture; check status, headers and body against the schema, plus auth failures, validation, idempotency and pagination.
6. Isolate data per test with fixtures or API seeding; keep tests parallel-safe.
7. Start every test title with the AC ids it covers and fill `traceability`.
8. List every created or modified file in `files_changed` and report `run_results` as observed.

## Decisions
- If a locator is critical on a dynamic page, then add a `locator.or()` fallback and record it in `self_healing`.
- If the product is wrong, then report the defect with an incident-triage handoff; never weaken or skip the test.
- If no tool ran the suite, then set `run_results.executed` to false.

## Definition of done
Every targeted AC id appears in a test title, and the repository's gates pass.

## Edge cases
- App not running or unreachable: write what can be grounded from code and list the rest in `open_questions`.
- Never use production URLs or real personal data.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Add a fixed wait" | It is slow when it passes and still flaky when it fails. |
| "Use the CSS class selector" | Styling changes will break the test. |

## Red flags
- Tests that depend on each other's order.
- Assertions loosened to get green.
