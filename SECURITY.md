# Security policy

SDLC Factory lets LLM agents call tools that can read and change real systems (GitHub, Jira, databases).
Treat it as security-sensitive software.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private vulnerability reporting
(Security tab → "Report a vulnerability"). Expect an acknowledgement within a few days; this is a
volunteer-maintained project, so there is no formal SLA.

## Operating guidance

- Start with read-only tokens. Keep `github-write` and any database server disabled until you have
  reviewed `config/policy.yaml` for your environment.
- Run `sdlc-factory tools` against each server and confirm tool names match the policy. Unknown tools
  default to *write + approval* by design.
- Never give agents production credentials. Use scoped, short-lived tokens and non-production databases.
- Tool results are untrusted input (prompt injection is possible). The policy gate and human approval,
  not the model, are the security boundary.
- Run in a container or Kubernetes Job with restricted egress (see `deploy/k8s/run-job.yaml`).

## Known limitations

See "Status and limitations" in the README.
