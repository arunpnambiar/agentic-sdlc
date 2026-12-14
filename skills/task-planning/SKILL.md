## Purpose
Split a spec into units small enough to build and verify one at a time.
## When to use this
A spec or clear requirement exists and the work spans more than one change.
## Inputs
- The spec.
- A read of the modules the work touches.
## Steps
1. Read the spec and the code it affects.
2. Slice vertically: each task delivers one observable behaviour across the layers it needs.
3. For each task give an id, acceptance check, files likely touched and dependencies.
4. Order by risk and dependency; put the thing most likely to sink the plan first.
5. Add a checkpoint after every few tasks where a human can stop or redirect.
6. Write `tasks/plan.md` from `files/plan-template.md`: `Status: draft` first, then the source spec.
7. Read the draft once as a critic (missing cases, needless tasks, unused existing code) and fix it before showing it.
8. Show the plan and revise it as asked. Only the person who approves it changes the status.
## Decisions
- If a task needs more than about five files, then split it.
- If a task has no check, then it is not a task yet.
- If a plan exists for a different spec, then ask before replacing it.
## Definition of done
Every acceptance criterion maps to a task, and every task has a check.
## Edge cases
- Unknown technology: make the first task a time-boxed spike whose output is a decision.
- Shared migration or contract: schedule it before its consumers and keep it backward compatible.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Database first, then API, then UI" | Layer slices show nothing working until the last day. |
| "I will keep the plan in my head" | The next session starts without your head. |
## Red flags
- A task called "integration" or "testing" at the end.
- No task can be demonstrated on its own.
