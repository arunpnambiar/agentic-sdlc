## Purpose
Make code easier to read and change while it does exactly what it did before.
## When to use this
Code works but is hard to follow, duplicated, deeply nested or far longer than its job.
## Inputs
- The target files and their tests.
- `params.scope`: paths that may change. Default: what was recently edited.
## Steps
1. Read the code, its callers and its history of why it was written.
2. Run tests; if the behaviour is untested, add characterisation tests first.
3. Apply one simplification at a time: guard clauses, clearer names, removing dead paths, merging true duplicates.
4. Run tests after each.
5. Report behaviour you noticed that looks wrong; do not fix it silently.
## Decisions
- If you cannot say why something is there, then do not remove it yet.
- If two blocks look alike but change for different reasons, then keep both.
- If a change would be hundreds of mechanical lines, then use a codemod.
- Never touch blocks marked `sdlc:protect`.
## Definition of done
Tests pass unchanged, public behaviour and errors are identical, and the diff stays in scope.
## Edge cases
- Performance-tuned code: measure before and after.
- Ordering, rounding, time zones and error types are behaviour.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "This check can never happen" | Find the commit that added it first. |
| "While here, I will improve the behaviour" | Then the change is no longer safe to review as a refactor. |
## Red flags
- Test expectations edited to match the new code.
- Fewer lines but cleverer expressions.
