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

## Combining them
- One coordinator owns the result. A persona does not call another persona.
- Read-only reviewers can run side by side; merge their reports afterwards.
- `/sdlc-ship` does this: review, security, tests and speed, then one go or no-go.
- "Edits code?" is an instruction to the persona, not an enforced permission. In the engine, tool access
  comes from each skill and `config/policy.yaml`.
