## Purpose
Turn "good enough" into numbers and commands that every change must pass.
## When to use this
No written standards exist, agents produce more code than anyone reviews, or checks keep being silenced to get a green build.
## Inputs
- Manifests, lint and test config, coverage output and CI workflows.
- `params.mode`: `setup` (default), `check`, `guard` or `ratchet`.
## Steps
1. Detect what exists. Report it instead of asking for it.
2. Ask at most four questions: extra dimensions, block or warn, targets or hold today's values, slowest acceptable check.
3. Write `CONSTRAINTS.md`: a floor that never drops, enforced numbers with their reason and command, and exceptions with owner and expiry.
4. Place checks by cost: seconds in the edit loop, under two minutes at task end, the rest in CI.
5. In `guard` mode, search the diff for lowered thresholds, skipped or deleted tests, new suppressions and stubs.
6. In `ratchet` mode, record today's measured values as the new floor.
## Decisions
- If a number has no tool to measure it, then leave it out.
- If today's code fails a proposed limit, then hold today's value and ratchet, do not set a gate everyone ignores.
- If a change weakens a constraint, then stop and ask its owner.
## Definition of done
Every constraint has a command that was run once, with its result recorded.
## Edge cases
- No running URL: drop accessibility and speed checks and say so.
- Legacy code: scope checks to changed lines.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Lower it just for this release" | Temporary limits without an expiry become the limit. |
| "That test is flaky, skip it" | Quarantine it with an owner and a date, or fix it. |
## Red flags
- A threshold changed in the same commit as the code that failed it.
- An exception with no owner.
