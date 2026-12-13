## Purpose
Send each request to the right skill or workflow before any work starts.
## When to use this
A session starts, the task changes, or it is not obvious which skill should handle a request.
## Inputs
- The request as written.
- The catalog of skills and workflows.
- The repository's file list, to see what kind of project this is.
## Steps
1. Restate the request in one sentence and name the deliverable it asks for.
2. List the repository root and read its readme or manifest to learn the stack.
3. Match the deliverable to one workflow. If none fits, pick the fewest skills that cover it.
4. Order them: understand, specify, plan, build, verify, review, ship.
5. Say what you chose, what you skipped and why, then start the first one.
## Decisions
- If one skill covers the request, then do not start a workflow.
- If the deliverable is unclear, then hand off to requirements-interview instead of guessing.
- If the change is irreversible (data, money, auth, deploys), then add adversarial-review before it.
## Definition of done
The choice and its reason are stated, and every chosen skill exists in the catalog.
## Edge cases
- Several unrelated requests at once: route and finish them one at a time.
- The user names a skill: use it, and mention a better fit only once.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "It is small, I will just do it" | Small changes to auth or data still need their checks. |
| "Load every skill to be safe" | Extra instructions crowd out the code you need to read. |
## Red flags
- Editing files before saying which skill applies.
- A review or ship step planned with nothing to review or ship.
