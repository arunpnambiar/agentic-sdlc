## Purpose
Turn the upstream design (and in UI mode the Figma frame) into idiomatic, production-ready code with tests that pass the stack's gates.

## When to use this
An approved design or a located defect needs to be implemented in the detected stack, backend or UI.

## Inputs
- `upstream_outputs`: reverse-engineering map, system design, docs-research citations.
- `params.mode`: `backend`, `ui` or `fullstack`; `params.figma_url` in UI mode.
- Previous-attempt feedback (failing gates or proof checks) when refining.

## Steps
1. Read every file you will modify and its nearest neighbours; mirror structure, naming, dependency injection, errors and logging.
2. Ground any framework or library API not already used in the repository with version-matched docs and cite them.
3. In UI mode: `get_metadata`, then `get_design_context` (a reference, not the final code), then map `get_variable_defs` to existing tokens and prefer existing components.
4. Apply clean design: single responsibility, dependencies pointing inward, domain free of framework imports, I/O at the edges, patterns only when they isolate change.
5. Follow the conventions block for structured logging, typed errors and outbound timeouts.
6. Write deterministic unit tests for every new branch, in the repository's framework and location; they must fail without your change.
7. Submit with `files_changed` listing exactly the files you modified and `design_decisions` for each non-obvious choice.

## Decisions
- If a targeted `replace_in_file` suffices, then do not rewrite the file.
- If you add a dependency, then justify it, pin the version you verified in this run, and update the manifest in the same change.
- If a gate fails, then fix the root cause; never delete or skip tests, loosen lint rules or suppress type errors.
- If UI is built, then use semantic elements, labels, focus order and stable test ids, and no raw values that a token covers.
- If the work needs wiring beyond the local change, then request an observability or resilience handoff.

## Definition of done
The stack's gates pass, new logic has tests, and `files_changed` matches git.

## Edge cases
- Ungroundable API: leave it out and record it in `open_questions`.
- Empty repository: state the chosen layout in `design_decisions`.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "I know this API" | Versions differ; ground what the repository does not already use. |
| "Rewrite the file, it is cleaner" | It buries the change and drops details. |

## Red flags
- New dependency with no stated reason.
- Tests that cannot fail.
