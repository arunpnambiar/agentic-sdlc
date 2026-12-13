## Purpose
Let every change be checked and released the same way, automatically.
## When to use this
A build or deploy pipeline is being set up, changed or is unreliable.
## Inputs
- Existing workflows and the project's commands.
- Where it deploys.
## Steps
1. Read the current pipeline and time each stage.
2. Order checks: format, lint, types, unit, integration, build, end to end.
3. Cache dependencies from lock files and pin third-party actions.
4. Give each job the fewest permissions; keep secrets away from untrusted pull requests.
5. Build one artifact and promote it between environments.
6. Make failure output say what to run locally.
## Decisions
- Ask before changing anything that deploys or holds secrets.
- If a check is flaky, then fix or quarantine it with an owner, never "retry until green".
- Never interpolate event text straight into a shell step.
## Definition of done
The workflow parses, its commands exist in the repository, and a rollback path is written.
## Edge cases
- Self-hosted platforms (such as Coolify): document health checks and how to redeploy the previous image.
- Database migrations run as their own reversible step.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Skip tests for a hotfix" | The hotfix is the change most likely to be wrong. |
| "Give the token write access to be safe" | It is safe only until the job is compromised. |
## Red flags
- `continue-on-error` on a required check.
- A deploy from a developer laptop.
