# Getting the project seen

No checklist guarantees stars. These are the things you control.

## Before you announce (protects your credibility)
- [ ] Run `/sdlc-discovery-workflow` and `/sdlc-debug` with a real model on a real repository.
- [ ] Run `npm run evals:behavior` (spends tokens) and publish the result, pass or fail.
- [ ] Try `npx skills add arunpnambiar/agentic-sdlc --list` in an empty folder. If it lists nothing useful,
      do not advertise that route.
- [ ] Record a 60 to 90 second screen capture of one command doing real work. Put it at the top of the README.

## Repository settings (GitHub web)
- **Description:** `42 agent skills with machine-checked proof for Claude Code, Copilot, Codex, Cursor and Antigravity`
- **Website:** `https://arunpnambiar.github.io/agentic-sdlc/`
- **Topics:** `agent-skills claude-code claude-code-plugin github-copilot codex cursor antigravity mcp ai-agents sdlc devsecops code-review`
- **Social preview:** Settings → General → upload `docs/social-preview.png`
- **Pages:** Settings → Pages → Source: GitHub Actions
- **Release:** tag `v0.2.0` and paste the CHANGELOG entry
- Turn on Discussions and label a few `good first issue` items.

## Draft: LinkedIn
> I built SDLC Factory: agent skills where "done" is checked by a machine, not claimed by the model.
> Each skill has proof checks against your git diff: tests changed with code, cited lines exist, no secrets.
> It is alpha and I want it broken. Which check would you add? <link>

## Draft: Show HN
> **Show HN: Agent skills that have to prove their work**
> Skill packs tell agents how to work. I wanted to know whether they did. Every skill here ships a proof file
> run against the diff and the files. It is alpha; what has and has not been tested is in the README.

## After launch
- Answer every issue within a few days.
- Write one short post per real problem a proof check caught. Evidence travels further than feature lists.
- Submit to curated lists of agent skills and Claude Code plugins, following each list's rules.
