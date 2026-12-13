## Purpose
Try to break a confident decision while it is still cheap to change.
## When to use this
Stakes are high (production, security, money, irreversible data), the code is unfamiliar, or a claim would be expensive to get wrong.
## Inputs
- The claim: what is believed to be true.
- The artifact: diff, design, migration or command.
- The contract it must satisfy.
## Steps
1. Write the claim in one or two sentences that could be false.
2. Extract the artifact and contract without your justification.
3. Review them as someone paid to find the failure. Use a fresh context or subagent if the tool has one.
4. Check each objection against the code or a command.
5. Reconcile: fix, accept with a stated reason, or reject with evidence.
6. Stop after at most three rounds and report what stays unresolved.
## Decisions
- If the objection cannot be checked, then list it as a risk for the user, not as fact.
- If another model is available and the user agrees, then it may review too; never send code elsewhere without asking.
## Definition of done
Every objection is fixed, accepted or rejected with evidence, and open ones are listed.
## Edge cases
- Trivial change: say it does not need this and stop.
- The reviewer finds nothing: state what it was asked to attack.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "I already thought about it" | You thought about it with the assumption that made the mistake. |
| "Review it after merging" | Then the cost of changing it has already been paid. |
## Red flags
- The reviewer was told why the author believes it is right.
- Every objection rejected with no command run.
