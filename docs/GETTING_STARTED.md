# Getting started

## 1. Install
In your application's folder (Node.js 18.3+ and git):

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc
```

This sets up GitHub Copilot, Claude Code, Codex and Antigravity. Name a tool to limit it, or `all` for every
supported tool. See [TOOLS.md](TOOLS.md).

## 2. Try one thing
The first time, type `/sdlc-baseline`: it reverse engineers the application into `docs/baseline/`. Before any
code change you get a plan in `tasks/plan.md` to revise or approve.

Then type `/sdlc-help` and describe your task, or go straight to a command:

| You have | Type |
| --- | --- |
| A rough idea | `/sdlc-interview` |
| Clear requirements | `/sdlc-spec`, then `/sdlc-plan` |
| A plan | `/sdlc-build` (add `auto` to run every task after one approval) |
| A bug | `/sdlc-debug` |
| A change to merge | `/sdlc-review` |
| A release | `/sdlc-ship` |

## 3. Check the result
Skills write their result to `.sdlc/<skill>.json`. With the Python package installed,
`sdlc-factory prove <skill> --result .sdlc/<skill>.json` checks it against your git diff.

## 4. Correct the playbook, not the chat
If a skill gets something wrong, record it once: see [DELEGATION_LOOP.md](DELEGATION_LOOP.md).
