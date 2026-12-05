# SDLC Factory

> **Status: alpha (v0.1).** Designed and unit/integration-tested with local stand-in servers and a scripted LLM. It has **not yet been validated against live GitHub/Jira/Figma/Sentry/Grafana MCP servers or a live model.** Review `config/policy.yaml` before pointing it at anything real. See [Status and limitations](#status-and-limitations).

An agentic SDLC orchestrator. A central **Orchestrator** plans a DAG of **skills** (reverse engineering,
architecture, LLD, docs research, code generation incl. Figma-to-code, clean-design review, test strategy,
Playwright automation, observability, resilience, DevSecOps, incident triage, application upgrade,
documentation, performance analysis). Each skill is a playbook in an
[AI Delegation Loop](docs/DELEGATION_LOOP.md). The skills work through
the official **MCP** servers for GitHub, Figma, Atlassian Rovo, Context7, Playwright, Chrome DevTools,
Sentry, Grafana and databases. Every tool call passes a least-privilege **policy + human-in-the-loop** gate.
Every code change passes a **verify → refine → rollback** loop.

* **Stack-agnostic.** Stacks are detected from manifests, and per-stack conventions and verification gates are YAML packs.
* **MCP-native.** Built on the official Python SDK v2 (`mcp>=2.3`), which speaks the stateless 2026-07-28 spec and still serves 2025-era servers. It supports Streamable HTTP and stdio.
* **Durable and scalable.** Run state is persisted with CAS after every transition, so any replica can resume a run.

## Use it on your application

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/arunpnambiar/agentic-sdlc)

It is not tied to one model vendor, and no MCP server needs configuring to start.

```bash
# inside Codex, GitHub Copilot, Antigravity or Claude Code, using that tool's model (no API key)
sdlc-factory export /path/to/your/app

# or let the factory drive the agents: Anthropic, OpenAI, Gemini or a compatible endpoint
sdlc-factory start /path/to/your/app --kind discovery   # reverse engineer a repository
```

Setup for both routes, the Actions workflow and forking: **[docs/FORKING.md](docs/FORKING.md)**.

## Quick start (development)

```bash
uv pip install -e ".[anthropic,dev]"
sdlc-factory validate                                         # config, policy, skills, conventions
sdlc-factory detect /path/to/repo                             # offline stack detection
sdlc-factory plan --request examples/requests/feature-checkout.yaml   # dry-run plan (no LLM / MCP)
sdlc-factory tools --server github-read                       # live tool list + policy decision per tool
ANTHROPIC_API_KEY=... GITHUB_READ_TOKEN=... sdlc-factory run --request req.yaml --interactive  # or OpenAI/Gemini
pytest && ruff check src tests && mypy                        # strict typing
```

Secrets come from environment variables (`${VAR}` in `config/mcp.json`). A server with a missing secret
is disabled and reported, not crashed. The skills that need it degrade gracefully.

## Layout

```
config/mcp.json            MCP servers (read/write split, read-only flags, scoped tokens)
config/policy.yaml         permission & HITL matrix (read / write / destructive / deny, skill scoping, guards)
conventions/*.yaml         per-stack idioms + ordered verification gates (add a stack = add a file)
skills/_orchestrator/      orchestrator system prompt + plan schema
skills/_shared/            shared JSON Schemas ($ref'd by skills)
skills/<id>/               skill.yaml + schemas/ (contract) and the playbook: SKILL.md (process),
                           files/ + examples/ (toolbox), proof.yaml (checks), notes.md (corrections)
action.yml                 run the factory from another repository's GitHub Actions
src/sdlc_factory/
  core/        orchestrator (DAG engine), planner (LLM + template fallback), state, typed errors
  mcp/         gateway (pool, policy, HITL, breaker, retry, audit), policy, approvals, workspace server
  skills/      registry (dynamic loading) + generic agentic runtime (tool loop, schema-validated output)
  stack/       detector + convention registry
  guardrails/  sandboxed gates, anti-hallucination checks, git worktree checkpoint/rollback
  resilience/  circuit breaker, retry with full jitter
  observability/ structlog JSON + OpenTelemetry (trace context propagated into MCP _meta)
  persistence/ SQLite (single node) / protocol for Postgres (multi-replica)
deploy/k8s/run-job.yaml    one Job per run, Playwright MCP native sidecar, egress policy
```

## Scaling out

Implement `StateStore` on Postgres (`UPDATE ... WHERE version = $n`) and run one Job (or one queue
consumer) per run. MCP 2026-07-28 removed transport sessions, so remote MCP calls can be served by any
replica. Long human approvals use `StoreBackedBroker`: the run waits on a persisted approval row, and
whoever approves (UI, Slack, Jira) writes the decision.

## Status and limitations

Be aware before you rely on this:

- **Not yet run against live remote MCP servers or a live LLM.** Tests use a stdio fixture server, in-process servers and a scripted model provider.
- **Per-tool names in `config/policy.yaml` are unconfirmed** for several vendors. Unknown tools fail safe to *write + approval*. Run `sdlc-factory tools` to verify them with your tokens.
- **Grafana service-account env var name is unverified**; check the vendor docs.
- **Postgres `StateStore` and a queue worker are not implemented.** SQLite single-node and one Kubernetes Job per run work today.
- **Static grounding checks cover Python and JS/TS only.** Other languages rely on the repo's own build/test gates.
- **Sentry MCP has no server-side read-only switch**, so enforcement is by this project's policy gate only.
- LLM output can be wrong. The verify → refine → rollback loop reduces, but does not eliminate, bad changes. Review every PR.

## Contributing, security, license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Licensed under [Apache-2.0](LICENSE).
Not affiliated with or endorsed by Anthropic, GitHub, Atlassian, Figma or any other vendor named here.
