# SDLC Factory: agent skills that have to prove their work

[![ci](https://github.com/arunpnambiar/agentic-sdlc/actions/workflows/ci.yml/badge.svg)](https://github.com/arunpnambiar/agentic-sdlc/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
![Skills](https://img.shields.io/badge/skills-42-success)

**42 software delivery skills for Claude Code, GitHub Copilot, Codex, Cursor, Antigravity and more.**
Each one comes with checks a machine runs on the result (289 in all), so "done" is more than the agent saying so.

> **Status: alpha (v0.2).** Tested with automated tests, stand-in servers and a scripted model. **Not yet validated
> against live MCP servers or a live model.** See [Status and limitations](#status-and-limitations).

**Start here:** [Autonomous SDLC Agent Team](#autonomous-sdlc-agent-team) ·
[Install for your tool](#use-it-in-your-application) · [Run it from the terminal](#run-it-from-the-terminal)

```
 DEFINE  ->  PLAN  ->  BUILD  ->  VERIFY  ->  REVIEW  ->  SHIP
 /sdlc-spec  /sdlc-plan  /sdlc-build  /sdlc-test  /sdlc-review  /sdlc-ship
```

## Plan first, on a documented system
1. **Baseline.** On first use the repository is reverse engineered into `docs/baseline/`: architecture, system
   design, API, data model, business logic, class and method level module notes, security, operations and risks.
   Later runs update what the code changed. Run it on its own with `/sdlc-baseline`.
2. **Plan.** You get a plan (approach, changes by file and method, tests, risks) and revise it as often as you like.
3. **Build.** Code changes only after you approve.

The engine enforces this. In coding tools it is an instruction to the model.

## Autonomous SDLC Agent Team

One lead, `sdlc-lead`, and 43 specialists. You give the team a ticket. The lead agrees acceptance criteria and a
plan with you, specialists build it, a reviewer in a fresh context sends findings back, and a **delivery gate** checks
the result before you review it. Details: **[docs/TEAM.md](docs/TEAM.md)**.

| Group | Agents (all start with `sdlc-`) |
| --- | --- |
| Lead | `lead` |
| Understand and design | `reverse-engineer`, `architect`, `system-designer`, `api-designer`, `database` |
| Build | `developer`, `ai-engineer`, `upgrader` |
| Check | `reviewer`, `tester`, `security-auditor`, `performance-auditor`, `accessibility-auditor` |
| Ship and support | `devops`, `documenter`, `incident-responder` |
| Languages | `javascript`, `typescript`, `python`, `java`, `csharp`, `cpp`, `c`, `rust`, `go`, `php`, `kotlin`, `html-css`, `shell` |
| Frameworks | `flutter`, `react`, `nextjs`, `angular`, `vue`, `svelte`, `nodejs`, `fastapi`, `django`, `flask`, `spring-boot`, `aspnet`, `laravel`, `wordpress` |

[Which agent to use](docs/AGENTS.md). Agents are installed for GitHub Copilot, Claude Code, Codex, Cursor and
Antigravity. You need Node.js 18.3+ and git.

### Step 1: open a terminal in your application's folder

```bash
cd /path/to/your/app
```

### Step 2: install the team (copy the line for your tool)

GitHub Copilot

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc copilot
```

Claude Code

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc claude
```

Cursor

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc cursor
```

OpenAI Codex

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc codex
```

Google Antigravity

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc antigravity
```

Then reload or restart the tool.

### Step 3: document your application (first time only)

Paste into the chat (in Codex, type `$sdlc-baseline`):

```text
/sdlc-baseline
```

It reads the code and writes the architecture, API, data model, business logic and module notes to
`docs/baseline/`.

### Step 4: give the team a ticket

In VS Code, pick `sdlc-lead` in the agent list first. Then (in Codex, type `$sdlc-job`):

```text
/sdlc-job add saved cards to checkout
```

### Step 5: read the plan, then revise it or approve it

You get acceptance criteria and `tasks/plan.md`. Ask for changes as often as you like:

```text
Revise the plan: also handle an expired card.
```

No code should change until you approve:

```text
I approve the plan. Set it to Status: approved and implement it.
```

### Step 6: review, then record what you decided

The team finishes by running the gate. You can run it yourself:

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc gate check
```

Read `tasks/jobs/<job>.review.md` first: it lists what needs your attention and the riskiest files. After the review,
record the result, which over time shows how much of the team's work you accept as it is:

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc gate outcome accepted --minutes 15
```

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc gate stats
```

To require the gate on pull requests, or to hand over a GitHub issue to Copilot, see [docs/TEAM.md](docs/TEAM.md).

### Ask one specialist directly

```text
Use the sdlc-python agent to fix the failing test in tests/test_orders.py.
```

```text
Use the sdlc-react agent to add loading and error states to the cart page.
```

```text
Use the sdlc-database agent to check the indexes behind the order history query.
```

```text
Use the sdlc-security-auditor agent to review the login flow. Do not change code.
```

In coding tools, plan-first and the review loop are instructions to the model; the gate is the part that runs as
code. The lead can only hand work to specialists if the tool can run agents. The team protocol has not yet run a real
ticket, so measure it before you rely on it.

### Run it from the terminal

The Python engine runs a job on its own with your model API key, stops at the plan, then implements and verifies
after you approve. It runs the skills, not the specialist agents above.

**1. Install the engine once**, in a folder outside your application (needs [uv](https://docs.astral.sh/uv/)):

```bash
git clone https://github.com/arunpnambiar/agentic-sdlc
uv tool install --editable "./agentic-sdlc[anthropic]"
```

**2. Set your API key.** macOS and Linux:

```bash
export ANTHROPIC_API_KEY="your-key"
```

Windows PowerShell:

```powershell
$env:ANTHROPIC_API_KEY = "your-key"
```

[OpenAI, Gemini and compatible endpoints](docs/FORKING.md#route-2-the-factory-runs-the-agents) work too.

**3. Start a job.** It stops at the plan (exit code 3) and prints where the plan file is:

```bash
sdlc-factory start /path/to/your/app --kind bugfix --title "Checkout total is off by one"
```

**4. Revise the plan** (optional, repeat as needed). Use the run id that `start` printed, from the same folder:

```bash
sdlc-factory revise <run-id> --feedback "also handle an empty basket"
```

**5. Approve.** It implements, verifies and reviews:

```bash
sdlc-factory go <run-id>
```

**6. Check the changes**, then merge them. Your checkout is untouched until you do:

```bash
git -C /path/to/your/app diff HEAD...factory/<run-id>
```

```bash
git -C /path/to/your/app merge factory/<run-id>
```

Kinds: `discovery`, `specify`, `feature`, `bugfix`, `incident`, `refactor`, `tests`, `review`, `upgrade`,
`document`, `performance`, `launch`. `feature` and `upgrade` also need `CONTEXT7_API_KEY`. Add `--interactive`
to approve in the same session, or `--auto-approve` to skip the stop. The engine runs your project's build and
test commands, so only point it at code you trust.

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/arunpnambiar/agentic-sdlc)

Details, the GitHub Actions workflow and forking: **[docs/FORKING.md](docs/FORKING.md)**.

## Use it in your application

![Install, then a proof run that fails on a missing test and passes once the test is added](docs/images/demo.gif)

The commands in the recording. Install (today it reports 69 skills and workflows and 44 agents; the recording is
older):

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc cursor
```

Check the agent's work. This needs the [Python package](#run-it-from-the-terminal), and the result file that the
skill writes:

```bash
sdlc-factory prove debugging --result .sdlc/debugging.json
```

You need Node.js 18.3+ and git. No API key and no MCP server: your coding tool supplies the model.

1. **Open a terminal in your application's folder** (not in this repository).
2. **Install for your tool.** Pick its section below.
3. **Reload the tool and describe your task.** `/sdlc-help` picks the right skill for you.

![The install and first command for each tool](docs/images/tools.gif)

With no tool named, `npx -y --allow-git=root github:arunpnambiar/agentic-sdlc` sets up Copilot, Claude Code, Codex and Antigravity together.
The pictures below are illustrations, not screenshots. **Version 0.2 has not yet been tried inside these tools**:
the installed file layout is tested, and the steps follow each tool's documentation.

### GitHub Copilot

![Copilot: install, reload VS Code, type /sdlc-debug](docs/images/use-copilot.png)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc copilot
```

In VS Code, reload the window, open Chat in **Agent** mode and type:

```text
/sdlc-debug checkout total is off by one
```

Type `/` to see every command, or pick an `sdlc-*` agent from the agent list. In Copilot CLI, `/skills` lists what
is installed. Files go to `.github/`.

### Cursor

![Cursor: install, reload, type /sdlc-debug in Agent chat](docs/images/use-cursor.png)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc cursor
```

Reload the window, open **Agent** chat and type:

```text
/sdlc-debug checkout total is off by one
```

Cursor also picks skills by itself when your request matches. Files go to `.cursor/`.

### Claude Code

![Claude Code: install, start a new session, type /sdlc-debug](docs/images/use-claude.png)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc claude          # add --hooks for the safety hooks
```

Start a new session and type:

```text
/sdlc-debug checkout total is off by one
```

Files go to `.claude/`.

### OpenAI Codex

![Codex: install a small set, restart, type $sdlc-debug](docs/images/use-codex.png)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc codex --only debug,debugging,review,code-review,test,test-driven-development
```

Restart Codex, then type this, or run `/skills`:

```text
$sdlc-debug checkout total is off by one
```

The small set above has no agents. Codex caps the size of its skill list, so with everything installed (as the
agent team needs) it may shorten descriptions or leave skills out.

### Devin Desktop (formerly Windsurf)

![Devin Desktop: install, reload, ask for a skill by name](docs/images/use-devin.png)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc windsurf
```

Reload the app and ask for a skill by name:

```text
Use the sdlc-debugging skill: checkout total is off by one
```

Devin Desktop still reads `.windsurf/skills/`.

### Antigravity, OpenCode, Kiro and Command Code

![Other tools: install under the tool's name, restart, ask by name](docs/images/use-others.png)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc antigravity     # or: opencode | kiro | commandcode
```

Restart the tool and ask for a skill by name (Antigravity also offers the `/sdlc-` commands):

```text
Use the sdlc-debugging skill: checkout total is off by one
```

### Gemini CLI

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc gemini
```

Google stopped serving Gemini CLI to individual accounts on 18 June 2026. It still works with enterprise licences
and paid API keys; otherwise install for `antigravity`.

### What to type

| You want to | Type (Codex: `$` instead of `/`) |
| --- | --- |
| Find the right skill | `/sdlc-help` |
| Shape a rough idea | `/sdlc-interview` |
| Write a spec, then a plan | `/sdlc-spec`, `/sdlc-plan` |
| Build the plan | `/sdlc-build` |
| Fix a bug | `/sdlc-debug` |
| Review before merging | `/sdlc-review` |
| Decide whether to release | `/sdlc-ship` |

### How it works

![Command, skill, work, result, proof, then your review](docs/images/how-it-works.png)

Automatic proof needs the [Python package](#run-it-from-the-terminal) (from a clone: `pip install -e .`). Without it the agent works through the
same checklist and says it was not machine-checked.

### Options

`--list`, `--only <names>`, `--global`, `--dry-run`, `--hooks`. `--only` installs the named skills and commands and
no agents. `--allow-git=root` is needed because npm 12 blocks packages fetched from git unless you allow them.

From a local clone, without npm fetching from GitHub, run this in your application's folder:

```bash
node path/to/agentic-sdlc/install/cli.mjs cursor
```

More: [Getting started](docs/GETTING_STARTED.md) · [Tools](docs/TOOLS.md) · [Hooks](docs/HOOKS.md)

### Or install it as a plugin

```bash
# GitHub Copilot CLI (for Claude Code, use `claude` in place of `copilot`)
copilot plugin marketplace add arunpnambiar/agentic-sdlc
copilot plugin install sdlc-factory@agentic-sdlc
```

## Why this one

- **Proof, not promises.** Cited lines must exist, reported files must match `git diff`, source changes need
  test changes, secrets are refused. Checks that need the engine's tool log are reported as unverifiable
  elsewhere, never as passed.
- **It learns in files you own.** Record a correction once and it travels with the skill ([how](docs/DELEGATION_LOOP.md)).
- **A gate outside the model.** Builds, tests, open findings, skipped tests and secrets are checked by code, on
  your machine or in CI ([how](docs/TEAM.md#what-the-gate-checks)).
- **An optional engine.** Plans a DAG of skills, gates every tool call through a least-privilege policy and
  rolls back changes that fail verification.
- **Optional safety hooks**, written in Node rather than bash ([hooks](docs/HOOKS.md)).

## Commands

| Command | Does |
| --- | --- |
| `/sdlc-help` | Which skill should I use |
| `/sdlc-interview` | Interview me about what to build |
| `/sdlc-spec` | Write the specification first |
| `/sdlc-plan` | Break the spec into tasks |
| `/sdlc-baseline` | Reverse engineer and document this repository |
| `/sdlc-job` | Deliver a ticket with the agent team |
| `/sdlc-build` | Build the plan in verified slices |
| `/sdlc-test` | Prove it works with tests |
| `/sdlc-debug` | Find and fix the root cause |
| `/sdlc-constraints` | Set or check the quality bar |
| `/sdlc-review` | Review before merging |
| `/sdlc-simplify` | Simplify without changing behaviour |
| `/sdlc-a11y` | Audit accessibility |
| `/sdlc-webperf` | Audit and improve web performance |
| `/sdlc-ship` | Decide whether to release |

Longer jobs run as workflows, `/sdlc-<name>-workflow`: `discovery`, `feature`, `bugfix`, `incident`, `tests`, `review`, `upgrade`, `document`, `performance`, `refactor`, `specify`, `launch`.

## All 42 skills

### Discover and define

| Skill | Use when |
| --- | --- |
| [skill-routing](skills/skill-routing/SKILL.md) | A session starts, the task changes, or it is not obvious which skill should handle a request. |
| [idea-refinement](skills/idea-refinement/SKILL.md) | The user has a rough concept, a product thought or a "what if" and no settled direction. |
| [requirements-interview](skills/requirements-interview/SKILL.md) | The request is underspecified, two readings would lead to different work, or the user says "interview me" or "grill me". |
| [specification](skills/specification/SKILL.md) | A new project, feature or significant change is about to start and no current spec exists. |
| [reverse-engineering](skills/reverse-engineering/SKILL.md) | A request needs to understand a repository: reverse engineer it, map it, find the blast radius of a change, or prepare a refactor, migration or upgrade. |
| [docs-research](skills/docs-research/SKILL.md) | A change depends on a third-party library or framework API, adds a dependency, or upgrades one. |

### Design and plan

| Skill | Use when |
| --- | --- |
| [system-architecture](skills/system-architecture/SKILL.md) | A request introduces services, crosses service boundaries, or needs a decision worth an ADR. |
| [system-design](skills/system-design/SKILL.md) | A feature, refactor or migration needs a low-level design before code is written. |
| [api-design](skills/api-design/SKILL.md) | A REST, GraphQL, event or module boundary is created or changed. |
| [task-planning](skills/task-planning/SKILL.md) | A spec or clear requirement exists and the work spans more than one change. |
| [quality-constraints](skills/quality-constraints/SKILL.md) | No written standards exist, agents produce more code than anyone reviews, or checks keep being silenced to get a green build. |
| [context-engineering](skills/context-engineering/SKILL.md) | A session or task starts, output quality drops, the agent invents APIs or ignores project conventions. |

### Build

| Skill | Use when |
| --- | --- |
| [incremental-delivery](skills/incremental-delivery/SKILL.md) | A change touches more than one file, or a plan has several tasks to implement. |
| [code-generation](skills/code-generation/SKILL.md) | An approved design or a located defect needs to be implemented in the detected stack, backend or UI. |
| [test-driven-development](skills/test-driven-development/SKILL.md) | Logic is added or changed, or a bug is fixed. |
| [frontend-engineering](skills/frontend-engineering/SKILL.md) | A user-facing page, component or interaction is built or changed. |
| [database-migration](skills/database-migration/SKILL.md) | A table, index, constraint or stored data changes while the application is in use. |
| [ai-feature-engineering](skills/ai-feature-engineering/SKILL.md) | A feature calls a language model, does retrieval, or lets a model use tools. |

### Verify

| Skill | Use when |
| --- | --- |
| [test-strategy](skills/test-strategy/SKILL.md) | A feature or bugfix needs a test plan, or a repository needs its coverage gaps found. |
| [playwright-automation](skills/playwright-automation/SKILL.md) | A UI or HTTP surface needs E2E or API tests derived from a test plan. |
| [browser-debugging](skills/browser-debugging/SKILL.md) | Something renders or behaves wrongly in a browser, or a UI change needs checking while it runs. |
| [debugging](skills/debugging/SKILL.md) | A test fails, a build breaks or behaviour differs from what is expected. |
| [incident-triage](skills/incident-triage/SKILL.md) | An error, outage or reported defect needs its cause located and a regression test specified. |

### Review and improve

| Skill | Use when |
| --- | --- |
| [code-review](skills/code-review/SKILL.md) | Before merging any change, whether written by a person or an agent. |
| [clean-design-review](skills/clean-design-review/SKILL.md) | A change set needs review against design principles and language idioms. |
| [adversarial-review](skills/adversarial-review/SKILL.md) | Stakes are high (production, security, money, irreversible data), the code is unfamiliar, or a claim would be expensive to get wrong. |
| [code-simplification](skills/code-simplification/SKILL.md) | Code works but is hard to follow, duplicated, deeply nested or far longer than its job. |
| [security-audit](skills/security-audit/SKILL.md) | A change handles input, authentication, authorisation, money, personal data or third parties, or a security review is asked for. |
| [security-hardening](skills/security-hardening/SKILL.md) | Untrusted input, sign-in, stored data or an outside integration is being built, or audit findings need fixing. |
| [performance-analysis](skills/performance-analysis/SKILL.md) | The request is about latency, throughput, memory, cost or scaling problems in existing code. |
| [performance-optimization](skills/performance-optimization/SKILL.md) | A speed target is missed or a regression is suspected. |
| [accessibility](skills/accessibility/SKILL.md) | A page or component is being audited or prepared for release. |

### Ship and run

| Skill | Use when |
| --- | --- |
| [git-workflow](skills/git-workflow/SKILL.md) | Changes are being committed, branched, merged, tagged or released. |
| [ci-cd](skills/ci-cd/SKILL.md) | A build or deploy pipeline is being set up, changed or is unreliable. |
| [devsecops](skills/devsecops/SKILL.md) | Code changes passed their gates and are ready for scanning, CI and a pull request. |
| [observability](skills/observability/SKILL.md) | New or changed services, endpoints or consumers need logs, metrics and traces. |
| [resilience](skills/resilience/SKILL.md) | A change adds outbound calls, queues or persistence that need error handling and protection. |
| [shipping-launch](skills/shipping-launch/SKILL.md) | A change is about to reach real users. |

### Evolve

| Skill | Use when |
| --- | --- |
| [application-upgrade](skills/application-upgrade/SKILL.md) | The request is to upgrade, update or migrate versions of a runtime, framework or dependency. |
| [deprecation-migration](skills/deprecation-migration/SKILL.md) | An old system, API, flag or dependency is being replaced or removed. |
| [documentation](skills/documentation/SKILL.md) | The request is to document a repository, write onboarding or architecture notes, or refresh a stale README. |
| [baseline-docs](skills/baseline-docs/SKILL.md) | A repository has no baseline documents in docs/baseline/, or they are behind the code. |

## Quick start (development)

```bash
uv pip install -e ".[anthropic,dev]"
npm ci && npm test && npm run lint:skills && npm run evals   # skills and installer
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
hooks/                     optional Claude Code hooks
evals/ scripts/            routing and behaviour evals, linter, plugin and site builders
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

- **The 26 skills added in 0.2 have not been run with a live model.** Structure, routing and proof wiring are tested.
- **The agent team has not yet run a real ticket.** The delivery gate is tested on Node and Flutter projects; its
  Java, Python, Go, Rust and .NET commands have not been run.
- **Not yet run against live remote MCP servers or a live LLM.** Tests use a stdio fixture server, in-process servers and a scripted model provider.
- **Per-tool names in `config/policy.yaml` are unconfirmed** for several vendors. Unknown tools fail safe to *write + approval*. Run `sdlc-factory tools` to verify them with your tokens.
- **Grafana service-account env var name is unverified**; check the vendor docs.
- **Postgres `StateStore` and a queue worker are not implemented.** SQLite single-node and one Kubernetes Job per run work today.
- **Static grounding checks cover Python and JS/TS only.** Other languages rely on the repo's own build/test gates.
- **Sentry MCP has no server-side read-only switch**, so enforcement is by this project's policy gate only.
- LLM output can be wrong. The verify → refine → rollback loop reduces, but does not eliminate, bad changes. Review every PR.

## More

[Anatomy of a skill](docs/SKILL_ANATOMY.md) · [Adoption](docs/ADOPTION.md) · [Checklists](docs/CHECKLISTS.md) ·
[Comparison](docs/COMPARISON.md) · [Changelog](CHANGELOG.md)

## Contributing, security, license

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Licensed under [Apache-2.0](LICENSE).
The lifecycle coverage was benchmarked against [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills);
the playbooks here were written independently. Not affiliated with or endorsed by Addy Osmani, Anthropic,
GitHub, Atlassian, Figma or any other vendor named here.
