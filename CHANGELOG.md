# Changelog

## Unreleased
### Added
- 30 specialist agents for languages, frameworks, databases, system design, API design and AI features.
- `sdlc-lead` lists the specialists and how to hand work to them.
### Changed
- Plans are rejected when a code change does not depend on discovery, or `devsecops` is not the last step.
  Handoffs must follow the same rules, and a pending `devsecops` step waits for them.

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
