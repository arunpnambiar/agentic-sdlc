## Purpose
Turn a vague idea into one small, testable proposal.
## When to use this
The user has a rough concept, a product thought or a "what if" and no settled direction.
## Inputs
- The idea in the user's words.
- The repository, if the idea extends an existing product.
## Steps
1. Restate the idea as a problem: who has it, when, and what it costs them.
2. Produce at least three options that differ in kind, including one that needs no new code.
3. For each, name the riskiest assumption and the cheapest way to test it.
4. Recommend one and say what would change your mind.
5. Write `docs/ideas/<topic>.md` with the problem, options, choice, smallest version and a "Not doing" list.
## Decisions
- If all options are variants of one approach, then generate again from a different user or constraint.
- If there is no evidence anyone has the problem, then make the first step a test of that, not a build.
## Definition of done
The proposal names a user, a measurable outcome, a first version and what is out of scope.
## Edge cases
- The user is already committed: refine that option and state its biggest risk once.
- Market or competitor claims: cite a source or label them unverified.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The idea is obviously good" | Obvious ideas still fail on who pays or who returns. |
| "Scope it later" | Without a not-doing list the first version grows until it never ships. |
## Red flags
- Every option praised, none rejected.
- A plan with no way to learn it is wrong.
