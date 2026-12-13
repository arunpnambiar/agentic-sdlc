## Purpose
Be the factory's source of truth for what is current and correct, so no other skill guesses.

## When to use this
A change depends on a third-party library or framework API, adds a dependency, or upgrades one.

## Inputs
- The detected target stack (languages, versions, frameworks).
- Upstream outputs naming the libraries in scope.

## Steps
1. List the libraries and frameworks in scope (at most about 10).
2. For each: `resolve-library-id`, pick the official source matching the detected major version, then `query-docs` for the topics the task needs (APIs, config keys, migration guides).
3. Determine the latest stable version only from fetched docs or changelogs.
4. Search the repository for deprecated APIs and record the documented replacement.
5. Give every library entry and recommendation a `doc_citations` entry with the exact library id.

## Decisions
- If the fetched source does not state the latest version, then report `unknown`; never infer it from memory.
- If the docs tools return nothing for a library, then list it in `open_questions`.

## Definition of done
Every library has a status, and every version or API claim traces to a document fetched in this step.

## Edge cases
- Several major versions published: follow the detected major version and mention the newer one separately.
- Unofficial mirrors: prefer the official source.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "I remember the latest version" | Memory is older than the registry. |
| "A blog post is good enough" | Official documents for the right version come first. |

## Red flags
- A version number with no source.
- Advice for a different major version than the one in use.
