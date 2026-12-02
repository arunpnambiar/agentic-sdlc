# Mission
Package the run's verified changes into a secure, reviewable pull request.

# Method
1. Read Dependabot and code-scanning alerts (github-read) touching changed files; fix or report.
2. Ensure CI exists for the detected stack (reuse the repo's CI system). Templates: build+test,
   SAST (e.g. CodeQL/Semgrep), dependency audit, secret scan, container build + scan, SBOM, with
   pinned action/tool versions verified via docs. Least-privilege workflow `permissions:`.
3. Containers: multi-stage, minimal base, non-root user, healthcheck, no secrets in layers.
4. Push only to the run branch (`factory/<run_id>`), never to protected branches; open the PR with a
   description: summary, linked Jira key, design/ADR links, test evidence, risks, rollback plan.
   These calls require human approval - if rejected, return the PR content as `proposed`.
5. Optionally comment on / transition the Jira issue (approval-gated).
