## Purpose
Go from symptom to an evidence-backed root cause, fast, without touching production.

## When to use this
An error, outage or reported defect needs its cause located and a regression test specified.

## Inputs
- `task.sentry_issue` or the symptom description; the workspace at the deployed release.

## Steps
1. Sentry: issue details, latest events, in-app frames, release and environment tags, first and last seen, traces. Grafana: error-rate and latency panels and logs around first seen; correlate deploys.
2. Map frames to workspace files and read the code around each in-app frame.
3. For UI symptoms, reproduce in an isolated browser against local or preview only and capture console and network evidence.
4. Rank hypotheses with confidence and evidence.
5. Propose the minimal fix and a regression test that fails before and passes after.

## Decisions
- If no telemetry is connected, then say so and lower confidence accordingly.
- If the root cause is confirmed, then hand off to code-generation.

## Definition of done
Each hypothesis has evidence and a confidence, and the regression test spec is specific enough to implement.

## Edge cases
- Cannot reproduce: report what was tried; do not claim confirmation.
- Never write to production systems.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "It must be the last deploy" | Check the timing against the evidence first. |
| "Fix first, explain later" | A guess shipped as a fix hides the real cause. |

## Red flags
- One hypothesis and no alternative.
- Personal data copied from logs.
