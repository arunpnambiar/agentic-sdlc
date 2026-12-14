## How to work
- Write the evaluation set and pass mark before tuning prompts.
- Treat model output and retrieved text as untrusted; limit what tools can do.
- Keep the model provider replaceable, and set timeouts, budgets and a fallback.
- Do not log personal data or secrets in prompts.

## Check
Run the evaluation set and report pass rate, latency and cost as measured.

## Example
Ask: "Answer support questions from our docs."
```text
Case:  "Can I get a refund after 40 days?"
Pass:  cites the refund policy page and says what the page says
Fail:  states a period that is not in the retrieved text, or gives no citation
```
