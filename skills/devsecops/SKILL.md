## Purpose
Package the run's verified changes into a secure, reviewable pull request.

## When to use this
Code changes passed their gates and are ready for scanning, CI and a pull request.

## Inputs
- The run branch and upstream outputs; optional `task.jira_key`.

## Steps
1. Read Dependabot and code-scanning alerts touching the changed files; fix or report them.
2. Ensure CI for the detected stack, reusing the repository's CI system: build and test, SAST, dependency audit, secret scan, container build and scan, SBOM.
3. Harden containers: multi-stage, minimal base, non-root user, healthcheck, no secrets in layers.
4. Push only to the run branch `factory/<run_id>` and open the pull request using the toolbox template.
5. Optionally comment on or transition the Jira issue (approval-gated).

## Decisions
- If a call needing approval is rejected or unavailable, then return the pull request with `status: proposed`.
- If a scan was not run, then report `not-run`, never `pass`.
- If you write a workflow, then pin action and tool versions and set least-privilege `permissions`.

## Definition of done
The pull request is opened or proposed with summary, test evidence, risks and rollback plan, and every scan result is truthful.

## Edge cases
- Never push to a protected branch and never merge.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The scan warnings are probably false" | Show why before dismissing one. |
| "Push now, scan later" | A pushed secret is already exposed. |

## Red flags
- A pull request reported as opened with no tool call.
- A scan result with no command behind it.
