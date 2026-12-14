# Deliver a ticket with the team

For one ticket: a feature or a fix. A person decides twice: they approve the plan, and they review the result.
What agents tell each other goes into files, so any tool can take part and a person can read it.

## Files
- `tasks/plan.md`: the plan, with `Status: draft` or `Status: approved` on its first line.
- `tasks/jobs/<job>.json`: acceptance criteria, contract, handoffs and findings. Create it with `{{gate}} init <job>`.
- `tasks/jobs/<job>.review.md`: written by the gate. Never write or edit it.

## 1. Agree
1. {{baseline}}
2. Read the ticket and the code it touches.
3. Write criteria `AC-1`, `AC-2`, each one observable and testable. Ask about anything that would change them.
4. Write `tasks/plan.md` with `Status: draft`: the approach, the files by name, the tests, the risks and which
   specialist does what.
5. Show criteria and plan together and change them as often as asked. Set `Status: approved` only when the user
   approves. Change no code before that.

## 2. Contract
When more than one specialist is involved, write the API shapes, data fields and error cases into `contract`
before any code. A specialist that needs to change the contract stops and says so.

## 3. Build
- Pick the fewest specialists the change needs, from what the repository actually uses.
- Only one agent changes files at a time. Give each one the goal, the files, the criteria and the contract.
- Each criterion gets a test. Record it in `criteria[].tests` as `{"file": "...", "name": "..."}`, with the name
  exactly as written in the file. A criterion that only a person can check gets `"manual": "how to check it"`.
- After each specialist, add one line to `handoffs`: who, what changed, what the next one needs to know.

## 4. Cross-check
1. Start `sdlc-reviewer` in a new context. Give it the criteria, the contract and the diff, not the author's
   reasoning, and point it to the `Review checklist` in each specialist's agent file.
2. Add `sdlc-security-auditor` when sign-in, payment, a data migration or security rules change.
3. Reviewers do not edit code. They add to `findings`: `id`, `severity` (`critical`, `high`, `medium`, `low` or
   `info`), `location` as file:line, `title` and `status` `open`.
4. The author fixes each one, or explains in `reply`. The reviewer reads the change again and sets `fixed` or
   `disputed`.
5. Stop after two rounds. What is still `open` or `disputed` goes to the senior engineer.
6. Record who reviewed in `review.reviewers`. If your tool cannot start another agent, review in a separate pass
   yourself and set `review.mode` to `same-context`.

## 5. Gate
Run `{{gate}} check`. Fix what fails and run it again.

To get past the gate, never edit the review pack, weaken or skip a test, suppress a lint or type error, add a
waiver, or mark a finding `accepted-risk`. Waivers and accepted risks are the senior engineer's decision: ask.
If you cannot make it pass, stop and say what fails.

## 6. Hand over
Tell the user where the review pack is and what in it needs their attention. Use it as the pull request
description. After the review, the reviewer records the result, which shows over time how often the team's work is
accepted as it is:

```text
{{gate}} outcome accepted|reworked|rejected --minutes <review time>
```
