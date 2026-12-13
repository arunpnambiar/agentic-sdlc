## Purpose
Find how the system could be abused, with evidence, before someone else does.
## When to use this
A change handles input, authentication, authorisation, money, personal data or third parties, or a security review is asked for.
## Inputs
- The code or diff and its entry points.
- The data it holds and who may reach it.
## Steps
1. List assets, actors and trust boundaries.
2. Trace each entry point to the data it can reach.
3. Check object-level authorisation, injection, secrets, session handling, SSRF, file handling and logging of personal data.
4. Check dependencies and configuration.
5. Rank findings by impact and likelihood, each with a line and a fix.
## Decisions
- If a finding cannot be shown from code or config, then call it a question, not a vulnerability.
- Never run attacks against systems you were not asked to test.
- If a live secret is found, then report its location only and advise rotating it.
## Definition of done
Each finding has severity, evidence, impact and remediation.
## Edge cases
- AI features: model output and retrieved text are untrusted input.
- Payment webhooks: signature, replay window and idempotency.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "It is an internal service" | Internal networks get breached and internal users make mistakes. |
| "The framework handles security" | It does not know which user owns which record. |
## Red flags
- Identifiers from the request used with no ownership check.
- String-built queries or commands.
