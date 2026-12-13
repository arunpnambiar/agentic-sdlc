## Purpose
Close security gaps in the code with tests that show they stay closed.
## When to use this
Untrusted input, sign-in, stored data or an outside integration is being built, or audit findings need fixing.
## Inputs
- Audit findings or the feature.
- The framework's security facilities.
## Steps
1. Read the affected path end to end.
2. Write a test that performs the abuse and expects refusal.
3. Validate input by allow-list at the boundary.
4. Enforce authorisation next to the data access.
5. Move secrets to configuration and pin new dependencies.
6. Run the abuse test and the suite.
## Decisions
- Use the framework's mechanism; do not write your own crypto or session handling.
- Ask before changing authentication, permissions, CORS or anything that could lock users out.
- If a secret was committed, then removing it is not enough: tell the user to rotate it.
## Definition of done
Each fix has a test that fails without it.
## Edge cases
- Old clients: tighten in report-only mode first where possible.
- Error messages must not reveal whether an account exists.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The frontend validates it" | Attackers do not use your frontend. |
| "Nobody will guess the id" | Ids leak through logs, links and screenshots. |
## Red flags
- A disabled certificate or signature check.
- Wildcard origins with credentials.
