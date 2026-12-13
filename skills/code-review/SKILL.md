## Purpose
Decide whether a change improves the health of the codebase, and say what blocks it.
## When to use this
Before merging any change, whether written by a person or an agent.
## Inputs
- The diff and its description or ticket.
- The tests that changed.
## Steps
1. Read the intent, then the tests, then the code.
2. Check correctness: edge cases, errors, concurrency, data loss.
3. Check readability and whether the design fits the codebase.
4. Check security: input, authorisation, secrets, dependencies.
5. Check performance: queries in loops, unbounded work, blocking calls.
6. Label each finding Critical, Required, Optional or Nit, with evidence and a suggested change.
7. Give a verdict: approve, approve with nits, or request changes.
## Decisions
- If the change passes about 300 lines of logic, then ask for a split and say how.
- If the change is better than before but not perfect, then approve and note the rest.
- Never approve what you did not read; say what was skipped.
## Definition of done
Every Critical and Required finding cites a line, and the verdict follows from them.
## Edge cases
- Generated or vendored files: review the generator or the version change.
- Your own code: hand off to adversarial-review.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Tests pass, so it is fine" | Tests cannot show what nobody thought to test. |
| "I will clean it up later" | Later has no owner. |
## Red flags
- Approval of a large diff in seconds.
- Deleted or weakened tests nobody mentioned.
