## Purpose
Make interfaces that are hard to misuse and safe to evolve.
## When to use this
A REST, GraphQL, event or module boundary is created or changed.
## Inputs
- Consumers and their needs.
- Existing contracts and naming.
## Steps
1. Find current contracts and their callers.
2. Write the contract before the implementation: types, OpenAPI, proto or schema.
3. Define one error shape with a stable machine-readable code.
4. Validate input at the boundary; trust types inside it.
5. Define paging, idempotency for retried writes, limits and authorisation per operation.
6. Add contract tests from a consumer's point of view.
## Decisions
- If a change removes, renames or narrows anything, then it is breaking: add beside, migrate, then remove.
- Assume callers depend on whatever they can observe, including ordering and error text.
- If a list can grow, then paginate it from the first version.
## Definition of done
The contract file matches the implementation and breaking changes are named.
## Edge cases
- Unknown enum values and extra fields: say how clients should treat them.
- Money: integer minor units with a currency code.
- Time: UTC with offset.
## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Only our app calls it" | Old app versions stay installed for months. |
| "Version it when it breaks" | By then clients already depend on the break. |
## Red flags
- 200 responses carrying errors.
- Database rows returned as the public shape.
