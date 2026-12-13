## Purpose
Move an application to newer language, framework or library versions without changing what it does.

## When to use this
The request is to upgrade, update or migrate versions of a runtime, framework or dependency.

## Inputs
- Reverse-engineering output (manifests, versions in use, blast radius) and docs-research output.
- `params.targets` to limit scope; `params.allow_major` to permit major version jumps.

## Steps
1. Read every manifest and lockfile and note the versions in use.
2. For each candidate, fetch the migration guide and release notes for the target version and cite them.
3. Order upgrades so each increment is small: tooling, then patch and minor, then one major at a time.
4. Edit the manifest, then fix each documented breaking change found by searching the code.
5. Report each upgrade under `applied` with the exact version written, and each skipped one under `deferred` with the reason.
6. List every modified file in `files_changed`.

## Decisions
- If `params.allow_major` is not set, then defer major upgrades and say what they would involve.
- If the target version is not stated by a docs tool, then defer it.
- If a gate fails and the fix is not documented, then revert that upgrade and defer it.

## Definition of done
Each applied version is in its manifest and traced to fetched docs, and the stack's gates pass.

## Edge cases
- Lockfiles cannot be regenerated here (no package manager tool): say which command the user must run.
- Gates run against the packages already installed, so a passing gate does not prove the new versions work: say so.
- Abandoned or end-of-life packages: propose a replacement under `deferred`; do not swap it silently.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Jump straight to the latest version" | Several breaking changes at once cannot be told apart. |
| "Pin the failing test off for now" | The test is telling you what the upgrade broke. |

## Red flags
- Many major versions bumped in one commit.
- A target version that no tool result shows.
