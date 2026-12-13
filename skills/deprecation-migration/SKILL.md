## Purpose
Remove what costs more than it gives, without breaking anyone who still uses it.
## When to use this
An old system, API, flag or dependency is being replaced or removed.
## Inputs
- What is being retired and its replacement.
- Code search, logs or metrics showing use.
## Steps
1. Find every consumer, including jobs, scripts and external clients.
2. Confirm the replacement covers what they rely on.
3. Announce with a date, mark as deprecated and log each remaining use.
4. Migrate consumers one group at a time, running old and new side by side when needed.
5. Remove only after usage stays at zero for an agreed period.
6. Delete code, config, docs and data together.
## Decisions
- If it must be gone by a date (security, cost), then the owner does the migration for consumers or provides tooling.
- If usage cannot be measured, then add the measurement before announcing removal.
- Ask before deleting data.
## Definition of done
No references remain and the removal can be explained from usage evidence.
## Edge cases
- Old mobile versions keep calling for months: plan a minimum-version response.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Keep it just in case" | It still needs patching and confuses every reader. |
| "Nobody uses it" | That is a claim; show the metric. |
## Red flags
- Removal in the same release as the announcement.
- A deprecation with no replacement or date.
