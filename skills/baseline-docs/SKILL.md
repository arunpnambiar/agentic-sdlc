## Purpose
Give every later change a trusted picture of the system, from architecture down to single methods.

## When to use this
A repository has no baseline documents in docs/baseline/, or they are behind the code. Run it before the first change.

## Inputs
- Reverse-engineering output.
- `params.commit`: the commit being documented. `params.since_commit` and `params.changed_files`: set when baseline documents already exist. `params.pending`: modules an earlier run did not reach.

## Steps
1. List the files and split the source into modules (a directory with one job). Read the manifests and entrypoints.
2. For each module, read its source files, then write `docs/baseline/modules/<module>.md` from `files/module-template.md`.
3. Write the system documents listed in `files/document-set.md`, using what the modules showed.
4. Write `docs/baseline/README.md`: index, coverage table, open questions, and the lines `Documented commit: <sha>` and `Pending modules: <directories or none>`.
5. Cite `path:line` for every statement about behaviour.
6. In the result, list each document with its evidence, each documented module with its source files and symbols, and every directory not yet documented in `pending_modules`.

## Decisions
- Document every class and type. Give full detail to public methods and to any method holding a business rule; name other private methods in one line.
- If the module has free functions instead of classes, then list each public function as a symbol.
- If `params.since_commit` is set, then update only the documents affected by `params.changed_files` and `params.pending`.
- If the repository is too large to finish, then document the modules that hold business rules and entrypoints first and list the rest as pending.
- If a section has nothing to say, then write that it has nothing to say and why; do not invent content.
- If a behaviour cannot be traced to a line, then put it in `open_questions`.

## Definition of done
All required documents exist, every source file is in a documented or pending module, and every listed symbol appears in its module document.

## Edge cases
- Generated, vendored and build output: name the directory and leave it out.
- Secrets or personal data: give the location, never the value.
- No API, database or user interface: say so in that document.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "The code documents itself" | The reader needs the reasons, flows and rules, which no single file holds. |
| "Summarise from the file names" | A wrong baseline misleads every later plan. |

## Red flags
- A method described without the file having been read.
- Diagrams with components that are in no module.
- An empty pending list for a repository that was only sampled.
