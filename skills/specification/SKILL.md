## Purpose
Agree in writing what will be built and how anyone can tell it is finished.
## When to use this
A new project, feature or significant change is about to start and no current spec exists.
## Inputs
- Agreed requirements, or the request.
- The repository's commands, layout and conventions.
## Steps
1. Read the existing spec, if any, and the manifests that define build and test commands.
2. Write `SPEC.md`, or `SPEC-<change>.md` when changing something already specified.
3. Cover: objective, users, acceptance criteria, commands, structure, code style, testing and boundaries.
4. Give every acceptance criterion an id and a way to observe it.
5. Under boundaries, list what to always do, ask first and never do.
6. Ask for approval before any planning or code.
## Decisions
- If a criterion cannot be observed, then rewrite it until it can or move it to open questions.
- If the request holds several separately testable parts, then spec them as modules with a build order.
## Definition of done
Every criterion has an id and an observation, and the unknowns are listed.
## Edge cases
- The code already disagrees with the old spec: report the drift and ask which is right.
- Very small change: a spec of ten lines is enough; skip none of the headings, write "none".
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The code will be the spec" | Code shows what happens, not what should happen. |
| "It will change anyway" | Changing a written line is cheaper than rebuilding a wrong assumption. |
## Red flags
- Words like "fast" or "easy" with no number or observation.
- Overwriting an earlier spec to record a small change.
