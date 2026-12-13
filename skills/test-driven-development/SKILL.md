## Purpose
Prove each behaviour with a test that failed before the code existed.
## When to use this
Logic is added or changed, or a bug is fixed.
## Inputs
- The behaviour or bug report.
- The repository's test framework, layout and command.
## Steps
1. Find the test command and run the suite to see the baseline.
2. Write one test for the next behaviour, named after what it should do.
3. Run it and confirm it fails for the expected reason.
4. Write the least code that passes.
5. Refactor while green, then run the whole suite.
6. Record the failing and passing runs in your result.
## Decisions
- If it is a bug, then the first test reproduces it.
- If the test passes before any change, then the test is wrong or the behaviour exists.
- If something is hard to test, then move the decision logic away from I/O instead of mocking everything.
- Prefer real objects, then fakes, then stubs; mock only what you cannot run.
## Definition of done
Every new behaviour has a test seen failing then passing, and the full suite is green.
## Edge cases
- No test setup: add the smallest one the stack normally uses and say so.
- Time, randomness, network: inject them so the test is repeatable.
- Crash safety: test by killing a process, not by raising an exception.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "I will add tests afterwards" | Tests written afterwards describe the code, bugs included. |
| "It is too simple to break" | A one-line rounding change loses money. |
| "The deadline is in ten minutes" | A test for the bug takes two and stops the second hotfix. |
## Red flags
- A new test never seen failing.
- Assertions on internal calls in place of results.
