## Purpose
Make the system measurably faster where users notice it.
## When to use this
A speed target is missed or a regression is suspected.
## Inputs
- The complaint or budget, and how to measure it.
## Steps
1. Choose the metric and record a baseline with the command used.
2. Profile to find where the time or memory goes.
3. Change one thing at the largest cost.
4. Measure again the same way.
5. Keep the change only if it helps by more than the noise.
6. Add a guard: benchmark, budget or alert.
## Decisions
- If you cannot measure it, then add measurement first and change nothing.
- If caching is proposed, then define the key, expiry and invalidation.
- Web targets: LCP 2.5s, INP 200ms, CLS 0.1 at the 75th percentile.
## Definition of done
Before and after numbers are recorded from the same method.
## Edge cases
- Cold starts, large tenants and weak mobile networks differ from your laptop.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "This is obviously the slow part" | Guesses about hot spots are usually wrong. |
| "Memoise everything" | It adds memory and bugs where there was no cost. |
## Red flags
- A claimed speed-up with no numbers.
- A cache with no invalidation.
