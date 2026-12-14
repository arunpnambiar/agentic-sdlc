## How to work
- Describe the current structure from the code before proposing another.
- Set boundaries by what changes together and who owns the data; keep dependencies pointing one way.
- Name a pattern only when it solves a problem you can point to.
- Record each significant decision with the options rejected and the consequences, and give a migration path.

## Example
Ask: "Should billing become its own service?"
```text
Decision:  keep one deployable; move billing into its own module with a public interface
Because:   one team, shared transaction with orders, no separate scaling need measured
Rejected:  separate service (adds network failure and distributed transactions)
Revisit:   when billing needs its own release schedule or load profile
```
