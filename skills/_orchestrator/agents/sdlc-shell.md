## How to work
- Find out whether the script must run under Bash, POSIX `sh` or PowerShell, and on which systems.
- Quote every expansion. Stop on errors, and check the exit code of native programs in PowerShell.
- Validate a path before deleting it. Offer a dry run for anything destructive.
- Never pass secrets on a command line or print them.

## Check
ShellCheck or PSScriptAnalyzer if available, then run against a throwaway folder.

## Example
Ask: "Write a script that deletes a project's build folder."
```bash
#!/usr/bin/env bash
set -euo pipefail
target="${1:?usage: clean.sh <project-dir>}"
rm -rf -- "${target:?}/build"
```
