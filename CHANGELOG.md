# Changelog

## Unreleased
### Added
- `baseline-docs` skill: architecture, system design, API, data model, business logic, class and method level
  documents in `docs/baseline/`, written on first use and updated as the code changes.
- Plan first: `sdlc-factory go` and `revise`, `--auto-approve`, and a richer plan template.
- `/sdlc-baseline` command.
- 31 specialist agents for languages, frameworks, databases, system design, API design and AI features.
- `sdlc-lead` lists the specialists and how to hand work to them.
- `/sdlc-job`: a team protocol with acceptance criteria, a written contract and an independent review loop.
- Delivery gate (`sdlc-factory-install gate check`): runs the build and tests, refuses open findings, weakened tests
  and secrets, and writes a review pack. `gate outcome` and `gate stats` record how often work is accepted as it is.
- Flutter specialist; reviewer checklists for Spring Boot, Java, Python, FastAPI, Next.js, React and TypeScript.
- `examples/gate-workflow.yml` and `docs/TEAM.md`.
### Changed
- Plans are rejected when a code change does not depend on discovery, or `devsecops` is not the last step.
  Handoffs must follow the same rules, and a pending `devsecops` step waits for them.
- **Breaking:** `start`, `run` and the GitHub Action stop before changing code until the plan is approved.
  The Action needs `auto-approve: true` to implement.
- Verification no longer runs build and test gates when a step only changed Markdown, reStructuredText or AsciiDoc.

## 0.2.0 (2026-12-14)
### Added
- README usage guide per tool, with animations and images.
- 26 skills, from requirements interview to launch decision (41 in total).
- 13 slash commands, `specify` and `launch` workflows, three auditor personas.
- Excuses-to-refuse and red-flag sections in every skill.
- Installer support for Cursor, Gemini CLI, OpenCode, Windsurf, Kiro and Command Code; `--list`, `--only`, `--hooks`.
- Optional Claude Code hooks: guard, session start, revalidating docs cache.
- Skill linter, routing evals, opt-in behaviour evals, searchable catalog site.
### Fixed
- The installer suggested the discovery workflow even when `--only` had left it out.
- The `code-generation` check `tests-listed` failed every run that reported added tests.
- Logging could write to a closed stream; two type errors under newer mypy.
