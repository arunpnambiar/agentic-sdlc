# Patterns
- Arrange, act, assert. One behaviour per test.
- Name: `<does what> when <condition>`.
- Mostly fast unit tests, fewer integration tests, very few end-to-end.
- Repeat a little in tests if it makes each one readable alone.
- Cover: empty, one, many, boundary, invalid, failure of a dependency.
- Anti-patterns: sleeping for timing, shared mutable fixtures, testing the framework, snapshotting everything.
