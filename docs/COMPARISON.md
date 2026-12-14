# Compared with addyosmani/agent-skills

[agent-skills](https://github.com/addyosmani/agent-skills) by Addy Osmani is the best-known pack of this kind,
and its lifecycle framing shaped this comparison. Checked against its commit `57d90c8` (2 December 2026).

| | agent-skills | SDLC Factory 0.2 |
| --- | --- | --- |
| Skills | 26 | 42 |
| Slash commands | 10 | 13, plus 12 multi-step workflows |
| Agent personas | 5 | 44 |
| Excuses and red flags per skill | yes | yes |
| Reference checklists | 7 | 7 |
| Hooks | session start, docs cache, simplify-ignore | session start, docs cache, guard (protected blocks, secrets, git) |
| Routing evals | yes | yes |
| Behaviour evals | per-skill cases, model graded | 4 scripted cases, checked by running the code |
| Result checks on real work | prose verification section | `proof.yaml` checks a machine runs |
| Orchestration engine with approvals and rollback | no | yes (Python, MCP) |

## Where agent-skills is ahead
- **Depth.** Its skills are long and detailed, often several hundred lines. Skills here average about 35, against about 290 there.
- **Proven use.** It has a large community. This project is alpha and largely untried against live models.
- **Install routes.** It documents `npx skills add` and native plugin manifests for several hosts. Here,
  `npx skills add` is untested.
- **Protected blocks.** Its hook hides marked code from the model. This one only refuses edits to it.

The playbooks here were written independently. Check both and use what fits.
