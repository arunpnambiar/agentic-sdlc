## Purpose
Change the database without downtime or lost data.
## When to use this
A table, index, constraint or stored data changes while the application is in use.
## Inputs
- Current schema, data size and the code that reads and writes it.
## Steps
1. Read the schema, the migration tool's history and every query touching the table.
2. Expand: add new structures without breaking the old code.
3. Backfill in batches that can be stopped and resumed.
4. Switch reads and writes, then verify counts and checksums.
5. Contract in a later release.
6. Write the rollback for each step and try it on a copy.
## Decisions
- Never edit a migration that has already run; add a new one.
- Ask before anything that drops, truncates or rewrites data, and confirm a backup was restored successfully.
- Create large indexes without blocking writes where the database allows it.
## Definition of done
Every step is reversible or explicitly approved as not, and old and new code both work during rollout.
## Edge cases
- Long transactions and lock queues can stop the whole service.
- Renames are add, copy, switch, drop.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The table is small" | It is small on your machine. |
| "We have backups" | An untested backup is a hope. |
## Red flags
- A column renamed or dropped in the same release as the code change.
- A backfill in one transaction.
