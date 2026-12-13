## Purpose
Let a new developer understand and run the repository from documents that match the code.

## When to use this
The request is to document a repository, write onboarding or architecture notes, or refresh a stale README.

## Inputs
- Reverse-engineering output.
- `params.target_dir` for new documents (default `docs/`).

## Steps
1. Read the existing documents, manifests and entrypoints.
2. Write what the system does, how to set it up, run it and test it, and how it is structured.
3. Take every command from a manifest, script or CI file you read.
4. Record for each document the `evidence` (path and line) behind it.
5. List every modified file in `files_changed`.

## Decisions
- If a document already exists, then update the stale parts instead of rewriting it.
- If a command or behaviour cannot be traced to a file, then leave it out and add it to `open_questions`.
- If the code looks wrong, then say so in `open_questions`; do not change code.

## Definition of done
Only documentation files changed, relative links resolve, and each document carries evidence.

## Edge cases
- Secrets in config files: name the variable, never the value.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Describe how it should work" | Readers will trust it as how it does work. |
| "Copy the old README forward" | Stale commands waste a new joiner's first day. |

## Red flags
- Statements with no file behind them.
- Setup steps nobody can run.
