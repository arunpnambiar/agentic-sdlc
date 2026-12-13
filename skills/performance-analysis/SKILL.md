## Purpose
Find where the application is likely to be slow or costly, and say how to prove it.

## When to use this
The request is about latency, throughput, memory, cost or scaling problems in existing code.

## Inputs
- Reverse-engineering output; `params.focus_paths` to limit scope.
- Metrics or database access when connected (read-only).

## Steps
1. Search for loops that call a database or network, unbounded queries or collections, blocking calls on async paths and repeated work.
2. Read each candidate before reporting it.
3. Rank by likely impact and give `evidence` as path and line.
4. Suggest the smallest change for each hotspot.
5. Write a measurement plan that would confirm or reject each one.

## Decisions
- If there is no measurement, then call it a likely hotspot, not a confirmed one.
- If code changes are wanted, then recommend a follow-up run; change nothing here.

## Definition of done
Each hotspot has resolvable evidence, a suggestion and a way to measure it.

## Edge cases
- Nothing found: say what was searched.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "This loop looks slow" | Say how to measure it before calling it a hotspot. |
| "Add a cache" | Invalidation is the hard part and needs a plan. |

## Red flags
- Claims of speed with no measurement.
- Ignoring data size.
