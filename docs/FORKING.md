# Use SDLC Factory in your own application

> **Alpha.** Nothing here has been validated against a live model, a live coding agent or live remote MCP
> servers.
> Try it on a repository you can afford to experiment with, and review every result.

## Two ways to use it

| | Route 1: inside your coding agent | Route 2: the factory runs the agents |
| --- | --- | --- |
| Works with | Codex, GitHub Copilot, Google Antigravity, Claude Code | Anthropic, OpenAI, Gemini, other Chat Completions endpoints |
| Model and billing | Your tool's own | Your API key |
| API key needed | No | Yes |
| Orchestration, approval gate, verify and rollback | No: your tool's own permissions apply | Yes |
| Proof checks | Those not needing a tool-call log | All |

### Route 1: inside your coding agent

```bash
git clone https://github.com/arunpnambiar/agentic-sdlc
uv tool install --editable ./agentic-sdlc        # puts `sdlc-factory` on your PATH
sdlc-factory export /path/to/your/app            # or: --for codex  (copilot, antigravity, claude)
```

Commit what it writes, add `.sdlc/` to `.gitignore`, then ask your agent for the job, for example
"reverse engineer this repository" or "upgrade this application".

| Tool | Skills are written to |
| --- | --- |
| Codex, Antigravity | `.agents/skills/sdlc-*` |
| GitHub Copilot | `.github/skills/sdlc-*` |
| Claude Code | `.claude/skills/sdlc-*` |

A short block is also added to `AGENTS.md`. Some tools read more than one of these folders and may list a
skill twice; export with `--for` for just the tools you use. Re-run `export` after changing a playbook.

The agent checks its work with `sdlc-factory prove <skill> --result .sdlc/<skill>.json`. It compares the
result with your uncommitted changes (use `--base <ref>` if the work is committed).

### Route 2: the factory runs the agents

The rest of this guide covers this route.

| Provider | Set |
| --- | --- |
| Anthropic | `ANTHROPIC_API_KEY` |
| OpenAI | `OPENAI_API_KEY`, `FACTORY_MODEL` |
| Gemini | `GEMINI_API_KEY`, `FACTORY_MODEL` |
| Other (Azure, local, gateway) | `FACTORY_BASE_URL`, `FACTORY_API_KEY`, `FACTORY_MODEL` |

`FACTORY_PROVIDER` picks one when several keys are set. `FACTORY_MODEL_PLANNER`, `_WORKER` and `_FAST`
override the model per tier. A GitHub Copilot subscription cannot be used here: use route 1.

## What you need for route 2

| Need | Required? | Unlocks |
| --- | --- | --- |
| One model provider (table above) | **Yes** | Every run. A run costs model tokens on your account. |
| `CONTEXT7_API_KEY` | No | The `feature` and `upgrade` kinds, which must cite library docs. |
| Other MCP tokens | No | See [Add MCP servers later](#add-mcp-servers-later). |

No MCP server has to be configured to start. The factory ships a built-in workspace server for reading
and editing your code, and any server with a missing secret is switched off.

"One click" means one click **after** the key is stored as a secret.

## Option A: run it from your repository's Actions tab

1. Copy [`examples/github-workflow.yml`](../examples/github-workflow.yml) to
   `.github/workflows/sdlc-factory.yml` in your application repository and commit it to the default branch.
2. In **Settings → Secrets and variables → Actions**, add your model key as a secret. For OpenAI or
   Gemini, also add the variable `FACTORY_MODEL`.
3. Open **Actions → SDLC Factory → Run workflow**, pick a kind, and run.
4. Download the `sdlc-factory-result` artifact: a JSON report and, if code changed, a `.patch`.
5. Apply the patch if you want it: `git apply --index <run-id>.patch`, then review and commit.

The workflow has `contents: read` only, so nothing is pushed or merged. For build and test gates to run,
set `setup-command` to whatever installs your dependencies.

Anyone who can read the repository can download the artifact, which may quote your code.

## Option B: GitHub Codespaces

Fork the factory, then **Code → Codespaces → Create codespace**. Codespaces asks for the secrets listed
in `.devcontainer/devcontainer.json` and installs everything. Then:

```bash
git clone <your-app-url> /tmp/app
sdlc-factory start /tmp/app --kind discovery
```

## Option C: local

```bash
git clone https://github.com/<you>/agentic-sdlc && cd agentic-sdlc
uv venv && uv pip install -e ".[anthropic,dev]"
export ANTHROPIC_API_KEY=...        # or another provider from the table above
sdlc-factory start /path/to/your/app --kind discovery
```

Your checkout is not modified: changes land on a `factory/<run-id>` branch in a separate git worktree.
The factory runs your project's build and test commands, so only point it at code you trust.

## What you can ask for

| `--kind` | What it does | Changes code? | Needs Context7 |
| --- | --- | --- | --- |
| `discovery` | Reverse engineer the repository, then propose an architecture | No | No |
| `document` | Reverse engineer, then write onboarding and architecture docs | Docs only | No |
| `performance` | Reverse engineer, then locate likely hotspots | No | No |
| `upgrade` | Map versions, research targets, upgrade, review, propose a PR | Yes | **Yes** |
| `feature` | Research, design, implement, review, test, propose a PR | Yes | **Yes** |
| `bugfix` | Locate, fix with a regression test, propose a PR | Yes | No |
| `refactor` / `migration` | Design, implement, review, propose a PR | Yes | No |
| `tests` | Plan tests and write Playwright automation | Yes | No |
| `review` | Clean-design review | Yes | No |
| `incident` | Triage an error, fix it, propose a PR (better with Sentry/Grafana) | Yes | No |

`start` uses a fixed plan for each kind. To let the model plan the steps, write a request file
(see [`examples/requests`](../examples/requests)) and use `sdlc-factory run`.

Without a GitHub write token, the "PR" is a proposed title and description in the report.

## Add MCP servers later

Set the variable and the server switches on. `config/mcp.json` lists the scopes each token should have.

| Server | Variables |
| --- | --- |
| GitHub (read / write) | `GITHUB_READ_TOKEN` / `GITHUB_WRITE_TOKEN` |
| Jira and Confluence | `ATLASSIAN_OAUTH_TOKEN` |
| Figma | `FIGMA_OAUTH_TOKEN` |
| Sentry | `SENTRY_OAUTH_TOKEN` |
| Grafana | `GRAFANA_URL`, `GRAFANA_SA_TOKEN` (and the `mcp-grafana` binary) |
| Postgres (read-only) | `PG_READONLY_URI` (and the `postgres-mcp` binary) |

In the workflow, pass them as `env:` on the factory step. Writes through these servers need human
approval, which a non-interactive run denies. Review [`config/policy.yaml`](../config/policy.yaml) first.

## Make your fork yours

- **Your standards:** edit `conventions/*.yaml` (idioms and the build/test commands).
- **Your process:** edit `skills/<id>/SKILL.md`, `proof.yaml` and `files/`. See
  [the delegation loop](DELEGATION_LOOP.md).
- **A new agent:** copy a folder in `skills/`, change `skill.yaml`, schemas and the playbook, then add a
  step to `TEMPLATES` in `src/sdlc_factory/core/planner.py` if `start` should use it.
- Point the workflow's `uses:` line at your fork. A private fork must allow access from other
  repositories in its Actions settings.

Run `sdlc-factory validate` after any change.
