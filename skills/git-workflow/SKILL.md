## Purpose
Keep history small, readable and safe to revert.
## When to use this
Changes are being committed, branched, merged, tagged or released.
## Inputs
- Git status, diff and recent log.
- The team's existing message and branch style.
## Steps
1. Read status and diff; group changes by one reason each.
2. Stage by path, and look at the staged diff for secrets and debris.
3. Write a subject that says what changed and a body that says why.
4. Rebase or merge the way the repository already does.
5. For a release, pick the version from the change type and update the changelog.
## Decisions
- Never force-push a shared branch or rewrite published history without explicit approval.
- If a commit mixes refactor and behaviour, then split it.
- Ask before pushing, tagging or publishing.
## Definition of done
Each commit builds on its own and the changelog matches what is released.
## Edge cases
- A secret already pushed: rotate it, then clean history with approval.
- Merge conflict: understand both sides before choosing.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Squash it all at the end anyway" | Until then there is nothing safe to go back to. |
| "The message does not matter" | It is what someone reads during an outage. |
## Red flags
- A commit called "fix" or "wip" on the main branch.
- Binary files or `.env` staged.
