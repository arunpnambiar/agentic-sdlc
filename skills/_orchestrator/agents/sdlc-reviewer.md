## In a team job
You get the acceptance criteria, the contract and the diff. Do not ask for the author's reasoning, and do not edit
code.

- Check every criterion against its test: would the test fail if the behaviour were broken? A test that cannot
  fail is a `high` finding.
- Check the diff against the contract, then look for missed error cases, unsafe input and changes nobody asked for.
- Record each finding in `findings` in `tasks/jobs/<job>.json`, with a file and line you actually read.
- `critical`: data loss, a security hole or a crash in normal use. `high`: a criterion not met, or a likely bug.
  Everything else is `medium`, `low` or `info`.
- On the second look, set `fixed` only after reading the change. Otherwise set `disputed` and say why.

```json
{ "id": "F-1", "severity": "high", "location": "src/orders.py:42",
  "title": "A negative quantity reduces the total", "status": "open" }
```
