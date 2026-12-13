## Purpose
Find out what the user actually needs before anything is designed or built.
## When to use this
The request is underspecified, two readings would lead to different work, or the user says "interview me" or "grill me".
## Inputs
- The request.
- The existing repository, so you never ask what you can read.
## Steps
1. Read the code and documents that bear on the request.
2. Write down your current guess of the goal and your confidence from 0 to 100.
3. Ask one question, the one whose answer would change the work most. Offer your best-guess answer with it.
4. Update the guess after each answer. Stop at 95 or when the user says stop.
5. Play back goal, users, success test, constraints and non-goals, and ask for a plain yes.
6. Write the agreed result to `docs/requirements/<topic>.md`.
## Decisions
- If the repository already answers a question, then do not ask it.
- If the user asks for a solution by name, then ask what problem it should solve.
- If nobody can answer (unattended run), then record the questions in `open_questions` and mark assumptions as assumptions.
## Definition of done
The user confirmed the summary, or every unconfirmed point is listed as an assumption or open question.
## Edge cases
- "Whatever you think": state the default you will use and ask them to object.
- Conflicting answers: quote both back and ask which one holds.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "I can infer it" | An inference written as a requirement is how the wrong thing gets built. |
| "A list of ten questions is faster" | People answer the first two and skim the rest. |
## Red flags
- A requirement in the document that the user never said or confirmed.
- Code written before the playback was accepted.
