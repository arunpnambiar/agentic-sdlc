# Agent personas

| Need | Agent | Edits code? |
| --- | --- | --- |
| Run a whole job | `sdlc-lead` | yes |
| Understand a codebase | `sdlc-reverse-engineer` | no |
| Design | `sdlc-architect` | no |
| Build or fix | `sdlc-developer` | yes |
| Review | `sdlc-reviewer` | only when asked |
| Test | `sdlc-tester` | tests |
| Pipelines and release | `sdlc-devops` | pipelines |
| Upgrade | `sdlc-upgrader` | yes |
| Document | `sdlc-documenter` | docs |
| Production errors | `sdlc-incident-responder` | yes |
| Security audit | `sdlc-security-auditor` | no |
| Speed | `sdlc-performance-auditor` | yes |
| Accessibility | `sdlc-accessibility-auditor` | yes |

## Specialists
Each has its own working rules, checks and an example in `skills/_orchestrator/agents/`.

| Area | Agents (all start with `sdlc-`) |
| --- | --- |
| Languages | `javascript`, `typescript`, `python`, `java`, `csharp`, `cpp`, `c`, `rust`, `go`, `php`, `kotlin`, `html-css`, `shell` |
| Frontend and mobile | `flutter`, `react`, `nextjs`, `angular`, `vue`, `svelte` |
| Backend | `nodejs`, `fastapi`, `django`, `flask`, `spring-boot`, `aspnet`, `laravel`, `wordpress` |
| Data and design | `database`, `system-designer`, `api-designer`, `ai-engineer` (and `architect` above) |

The languages and frameworks follow the top 15 of each in the
[2026 Stack Overflow Developer Survey](https://survey.stackoverflow.co/2026/technology/data). SQL is covered by
`database`, Bash and PowerShell by `shell`, jQuery by `javascript`, Express by `nodejs` and ASP.NET by `aspnet`.

## Combining them
For a whole ticket, use `/sdlc-job`: [the team and the delivery gate](TEAM.md).

- One coordinator owns the result. Only `sdlc-lead` hands work to other agents, and only in tools that can run
  agents; elsewhere you select the specialist yourself.
- Let one agent change files at a time.
- Read-only reviewers can run side by side; merge their reports afterwards.
- `/sdlc-ship` does this: review, security, tests and speed, then one go or no-go.
- "Edits code?" is an instruction to the persona, not an enforced permission. In the engine, tool access
  comes from each skill and `config/policy.yaml`.
