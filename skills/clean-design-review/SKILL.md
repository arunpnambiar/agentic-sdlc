## Purpose
Raise design quality without changing behaviour or scope.

## When to use this
A change set needs review against design principles and language idioms.

## Inputs
- The files changed in this run and their direct collaborators.
- The conventions block for the detected stack.

## Steps
1. Read the changed files and their direct collaborators.
2. Check, adapted to the language's paradigm: SOLID, dependency direction, cohesion, primitive obsession, temporal coupling, leaky abstractions, error handling, logging, concurrency hazards.
3. Apply mechanical, behaviour-preserving fixes covered by tests (extract method or class, interface at a boundary, strategy for conditionals).
4. Record everything else as a finding with `location` as `path:line` and a concrete suggestion.
5. When a pull request exists and params allow, post findings as a review (human-approved).

## Decisions
- If a fix could change behaviour or is untested, then record a finding instead of applying it.
- If a file is outside the change set and its collaborators, then leave it alone.

## Definition of done
Every finding has a resolvable location, and every applied fix is listed in `files_changed` with gates passing.

## Edge cases
- Nothing to fix: return empty findings and say what was checked.
- Functional or procedural code: judge by that paradigm's idioms, not class design.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "It works, so the design is fine" | Design problems show up on the next change. |
| "Add an interface for flexibility" | Abstraction with one user is cost without benefit. |

## Red flags
- Findings with no file or line.
- Style preferences reported as defects.
