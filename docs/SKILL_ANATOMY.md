# Anatomy of a skill

```
skills/<id>/
  SKILL.md        the process
  skill.yaml      description, allowed tools, handoffs, budget
  proof.yaml      5 to 10 checks run against evidence
  schemas/        input and output contracts
  files/          toolbox (checklists, templates, scripts), listed in files/INDEX.md
  examples/       work a human approved
  notes.md        corrections, newest first
evals/cases/<id>.json   3 requests that should find it, 2 that should not
```

`SKILL.md` needs these `##` sections: Purpose (one line), When to use this, Inputs, Steps (numbered),
Decisions, Definition of done, Edge cases, Excuses to refuse, Red flags.

Write the description with the words a user would type. Then run:

```bash
npm run lint:skills && npm run evals && npm run plugin && sdlc-factory validate
```
