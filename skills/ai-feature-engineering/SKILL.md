## Purpose
Make a model-backed feature whose quality, cost and safety can be measured.
## When to use this
A feature calls a language model, does retrieval, or lets a model use tools.
## Inputs
- The user task and examples of good and bad results.
- The provider and data involved.
## Steps
1. Collect real examples into an evaluation set before writing the prompt.
2. Ground the provider API and model names in current documentation.
3. Keep instructions and untrusted content separate; validate structured output.
4. Set timeouts, retries, token and spend limits and a fallback.
5. Gate actions with effects behind human approval and least privilege.
6. Run the evaluation set, record scores and cost, and repeat after each prompt or model change.
## Decisions
- If plain code solves it reliably, then do not call a model.
- Treat model output as untrusted input: never execute it or build queries from it unchecked.
- Ask before sending personal data to a provider.
## Definition of done
The evaluation set runs from one command and its result and cost are recorded.
## Edge cases
- Provider outage, refusal, truncated or invalid output.
- Indian languages and mixed-language input if your users write that way.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "It worked when I tried it" | Three tries are not an evaluation. |
| "The system prompt prevents misuse" | Instructions are not an access control. |
## Red flags
- An API key in client code.
- A tool that can delete or pay with no approval.
