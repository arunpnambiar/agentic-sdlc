# AI Delegation Loop

Every skill is a playbook with three layers, following the
[AI Delegation Loop guide](https://theactionableai.com/guides/ai-delegation-loop/read) by Actionable AI
(see also [John Bradshaw's summary](https://bradshaw.cloud/strategy/ai-delegation-loop/)).

| Layer | Where | Rule |
| --- | --- | --- |
| Process | `skills/<id>/SKILL.md` | Purpose, When to use this, Inputs, Steps, Decisions, Definition of done, Edge cases |
| Toolbox | `skills/<id>/files/` + `INDEX.md`, `examples/` | Reusable files, no dates or versions in names |
| Proof | `skills/<id>/proof.yaml` | 5 to 10 checks with evidence outside the model's opinion |
| Memory | `skills/<id>/notes.md` | Corrections, newest first |

`proof.yaml` is this project's addition: it makes the checks executable by the engine.

## What the engine does on every step

1. Loads the process, toolbox, past corrections and latest approved example into the skill's prompt.
2. Runs every proof check against the tool-call ledger, workspace, git diff, upstream outputs and request.
3. Records one line per check (`PASS`, `FAIL`, `N/A`, `UNVERIFIABLE`) with its evidence.
4. Sends failures back for another attempt (read-only skills get two attempts in total).
5. Stops the step if more than two checks fail on the first pass, naming the process rules involved.
6. Lists what it cannot verify, for you to check by hand.

## Your part: fix the playbook, not the chat

```bash
sdlc-factory start ../app --kind bugfix            # run
# diagnose: which layer failed?
#   process: a step or rule is missing    toolbox: something rebuilt or stale    proof: nothing caught it
# make the smallest durable edit in that layer, then record it:
sdlc-factory correct code-generation --layer process \
  --wrong "Changed a public signature without updating callers" \
  --change "Added a step to search callers first"
sdlc-factory start ../app --kind bugfix            # re-run from scratch
sdlc-factory compare <run-before> <run-after>      # first-pass proof results, before and after
```

- Recording the same mistake twice requires `--rule "if X then Y"`, which is added under Decisions.
- A mistake no check would have caught is a **proof** fix: add a check to `proof.yaml`.
- Keep good work: `sdlc-factory approve --run <id> --step <id>` saves it under `examples/`.
- Monthly: read each `notes.md` and delete toolbox files nobody uses.

After changing a skill folder, run `npm run plugin` and commit the result, so people who install the skills
get the change (CI fails if you forget).

Runs never write to a skill folder by themselves. Its content goes into system prompts, so automatic
writes would let untrusted tool output persist as instructions.

## Not covered

- The guide builds each `SKILL.md` through an interview of at least eight questions. These files were
  derived from the project's earlier skill instructions instead. Interview yourself and tighten them.
- `examples/` and `notes.md` start empty until real runs produce approved work and corrections.
- The Orchestrator prompt (`skills/_orchestrator`) is not a playbook; plans are validated by schema and
  graph rules.
