## Purpose
Release a change so that a problem is noticed early and undone quickly.
## When to use this
A change is about to reach real users.
## Inputs
- The diff or release, test results and upstream review reports.
## Steps
1. Gather evidence: tests, build, review, security, accessibility and speed reports.
2. Merge the findings; any Critical one means no-go unless the user accepts it by name.
3. Check configuration, migrations, flags, monitoring and support notes.
4. Plan the rollout in stages with numbers that stop it.
5. Write the rollback: trigger, exact steps, time to recover.
6. Write `docs/releases/<name>.md` with the decision.
## Decisions
- No rollback plan means no go.
- If a report is missing, then list it as unchecked instead of assuming it passed.
- Deploying is the user's action or needs their explicit approval.
## Definition of done
The record states GO or NO-GO, blockers, accepted risks and rollback.
## Edge cases
- Changes that cannot be rolled back (data, emails, payments) need a forward-fix plan.
- App store releases cannot be recalled: use server-side flags.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "It is Friday but tiny" | Size does not decide who is around to fix it. |
| "We will watch the logs" | Name the signal, the limit and the watcher. |
## Red flags
- A flag with no removal date.
- 100% rollout as the first stage.
