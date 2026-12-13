## Purpose
Keep the software working after every step of a larger change.
## When to use this
A change touches more than one file, or a plan has several tasks to implement.
## Inputs
- The plan or the next task, with its check.
- `params.mode`: `one` (default) or `auto` for every task after a single approval.
## Steps
1. Confirm the working tree is clean and tests pass before starting.
2. Read the files the slice touches.
3. Implement the smallest end-to-end behaviour, with its test.
4. Run tests, types, lint and build.
5. Commit only the files of this slice with a message that says why.
6. Mark the task done, then stop, or continue in `auto` mode.
## Decisions
- If unfinished work would be visible to users, then put it behind a flag that is off by default.
- If a step is irreversible or touches auth, money or data deletion, then stop and ask even in `auto` mode.
- If the baseline is already failing, then report it before changing anything.
## Definition of done
Each finished slice builds, passes tests and can be reverted on its own.
## Edge cases
- A refactor is needed first: do it as its own slice with no behaviour change.
- The plan turns out wrong: stop, update the plan, get agreement.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "I will test it all at the end" | A failure then has twenty possible causes. |
| "One big commit is tidier" | It cannot be reviewed or partly reverted. |
## Red flags
- Hundreds of changed lines and no test run.
- `git add -A` sweeping up unrelated files.
