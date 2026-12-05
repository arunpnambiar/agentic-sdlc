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

## Use it in your application

One command, run in your application's folder (needs Node.js 18.3+ and git). No API key, no Python, and no
MCP server to configure first: your coding tool supplies the model.

```bash
# Copilot, Claude Code, Codex and Antigravity
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc
# or only the tools you use: copilot claude codex antigravity
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc copilot
```

`--allow-git=root` is needed because npm 12 blocks packages fetched from git unless you allow them; this
allows only the one named on the command line.

It adds **15 skills, 10 workflows and 10 agents**. Add `--global` to install them for your user account
instead of one project, or `--dry-run` to see the files first. Then select what you want:

| Where | A workflow or skill | An agent |
| --- | --- | --- |
| GitHub Copilot in VS Code | type `/sdlc-` in Chat | agent list in the Chat view |
| GitHub Copilot CLI | `/sdlc-...` in your prompt | `/agent` |
| Claude Code, Claude Desktop **Code** tab | type `/sdlc-` | "use the sdlc-architect agent" |
| OpenAI Codex | `/skills` | "use the sdlc-architect agent" |
| Google Antigravity | type `/sdlc-` | "use the sdlc-architect agent" |

Start with `/sdlc-discovery-workflow` (reads your code, changes nothing), or `sdlc-lead` and say what you
need. Workflows: `discovery`, `feature`, `bugfix`, `incident`, `tests`, `review`, `upgrade`, `document`,
`performance`, `refactor`.

### Or install it as a plugin

```bash
# GitHub Copilot CLI (for Claude Code, use `claude` in place of `copilot`)
copilot plugin marketplace add arunpnambiar/agentic-sdlc
copilot plugin install sdlc-factory@agentic-sdlc
```

* **Claude Desktop:** Customize → Plugins → Add marketplace → `arunpnambiar/agentic-sdlc`, then install
  `sdlc-factory`. Chat loads the skills and workflows but not the agents. To work on a repository's files,
  use the Code tab.
* **Codex:** `codex plugin marketplace add arunpnambiar/agentic-sdlc`, then pick it under `/plugins`.

Plugin items carry the plugin's name, for example `/sdlc-factory:sdlc-feature-workflow` in Claude.

Checked so far: both the `npx` package and the plugin route load in GitHub Copilot CLI 1.0.77 (installed
from a local copy, against a stand-in model). VS Code, Claude, Codex and Antigravity are set up from their
documentation and **have not been tried**.

### Or let the factory drive the agents

With an Anthropic, OpenAI, Gemini or compatible API key, the Python engine adds orchestration, approval
gates and verify-and-rollback:

```bash
sdlc-factory start /path/to/your/app --kind discovery
```

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/arunpnambiar/agentic-sdlc)

Details, the Actions workflow and forking: **[docs/FORKING.md](docs/FORKING.md)**.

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
install/                   the one-command installer (`npx github:...`)
plugins/sdlc-factory/      generated from skills/ by `npm run plugin`; do not edit by hand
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
