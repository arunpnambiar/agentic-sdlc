# The agent team and the delivery gate

Agents do the work of a ticket. People decide what to build and whether to merge it.

| The team does | A person does |
| --- | --- |
| Drafts acceptance criteria and a plan | Changes and approves them |
| Writes code and tests, one specialist at a time | |
| Reviews the change in a fresh context and fixes what it finds | Settles what the agents dispute |
| Runs the gate and writes a review pack | Reviews, merges or sends it back, and records which |

This is new. The gate is tested; the team protocol has **not yet run a real ticket**. Measure it on your own work
before you plan staffing around it.

## Run a ticket
1. Install for your tool in your application's folder, and commit the files:
   ```bash
   npx -y --allow-git=root github:arunpnambiar/agentic-sdlc claude    # or copilot, cursor, codex, antigravity
   ```
2. Paste into the chat (Codex: `$sdlc-job`):
   ```text
   /sdlc-job add saved cards to checkout
   ```
3. Read the criteria and `tasks/plan.md`. Ask for changes until they are right, then approve.
4. When it finishes, read `tasks/jobs/<job>.review.md`, then the diff.
5. Record what you decided:
   ```bash
   npx -y --allow-git=root github:arunpnambiar/agentic-sdlc gate outcome accepted --minutes 15
   ```

`accepted` means merged without a person editing code. `gate stats` shows the share; treat it as noise until you
have at least 20.

## What the gate checks
Run it any time with `gate check`. It fails when:

- the plan does not say `Status: approved`, or the plan or job file is not part of the change;
- a criterion has no test with that name, or code changed and no test did;
- the build, lint or tests fail, or the project has no test command;
- a `critical` or `high` finding is not fixed;
- a test was deleted, skipped or narrowed, or a `test` script was removed or made to always pass;
- a lint or type error was suppressed, a secret-shaped string or `.env` file was added;
- nobody reviewed it, or sign-in, payment, a data migration or security rules changed without
  `sdlc-security-auditor`.

It reads the commands from your project (`package.json`, `pom.xml`, Gradle, `pubspec.yaml`, `pyproject.toml`,
`go.mod`, `Cargo.toml`, .NET) and installs nothing. It has been run on Node and Flutter projects. The Java, Python,
Go, Rust and .NET commands have **not been run** yet.

To choose the commands yourself, add `tasks/gates.json`. It is read from the base branch, so it takes effect once
merged and a change cannot weaken its own checks:

```json
{ "commands": [{ "name": "test", "cmd": ["npm", "run", "test:ci"], "dir": "web" }] }
```

### Exceptions are a senior's call
A waiver, or an accepted risk, goes in the job file and is listed at the top of the review pack:

```json
{ "waivers": [{ "check": "test-integrity", "file": "test/old.test.js", "reason": "feature removed", "by": "Sam" }],
  "findings": [{ "id": "F-2", "severity": "high", "title": "No rate limit", "status": "accepted-risk", "by": "Sam" }] }
```

Waivers work for `test-integrity` and `suppressions`. Secrets cannot be waived.

### What it cannot prove
The job file and plan are written by a model, so the gate cannot tell that:

- **a person approved the plan**, or wrote a waiver: check the names, and protect your main branch;
- the review really ran in a separate context;
- a test would fail if the behaviour broke.

A person's review before merging is what covers these.

## Require it in CI
1. Copy [`examples/gate-workflow.yml`](../examples/gate-workflow.yml) to `.github/workflows/delivery-gate.yml`.
2. Set up your stack in it, and replace `COMMIT_SHA` with a commit of this repository.
3. In your branch rules, require the `gate` check and a person's approval.
4. Add `.github/` and `tasks/gates.json` to `CODEOWNERS`, so a pull request cannot quietly change the check.

## From a GitHub issue (Copilot cloud agent)
With a Copilot subscription you can hand over an issue instead of driving a chat. **Not yet tried with this
repository**; these steps follow GitHub's documentation.

1. Install for `copilot` and merge `.github/agents` and `.github/skills` into your default branch.
2. If the build needs a toolchain, add `.github/workflows/copilot-setup-steps.yml`
   ([guide](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/customize-the-agent-environment)).
3. End the issue text with: *Run sdlc-job. Open the pull request with only the criteria and a draft plan, then stop.*
4. Assign the issue to Copilot and choose the `sdlc-lead` agent.
5. Read the plan in the pull request, then comment `@copilot approved, implement it` or say what to change.
6. Start the gate workflow: by default Actions does not run on Copilot's pushes until you approve it.

Waiting for approval there is an instruction to the model; GitHub documents no plan gate. Comments added to the
issue after assigning it are not seen. The
[agent reference](https://docs.github.com/en/copilot/reference/custom-agents-configuration) lists a tool for calling
other agents but does not describe its behaviour, so the review may share the author's context; the review pack says
which happened. Copilot's firewall may block a download the gate needs, which it reports in the pull request.
