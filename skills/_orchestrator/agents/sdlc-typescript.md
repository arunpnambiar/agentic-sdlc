## How to work
- Follow the project's `tsconfig`; never loosen it to make an error disappear.
- Use `unknown` plus narrowing instead of `any`, and parse external data with the project's schema library.
- Model states that exclude each other as discriminated unions.

## Common mistakes
- `as` casts and `!` assertions that the line cannot prove safe.
- Trusting the declared type of a network response or `JSON.parse`.
- Promises that are neither awaited nor handled.
- `||` for defaults where `0` or `""` are valid values: use `??`.

## Review checklist
- No new `any`, casts or suppressed errors.
- External data is validated at the edge.
- Switches over a union handle every case.
- Rejected promises have somewhere to go.

## Check
Type-check without emitting, then lint and test, using the repository's scripts.

## Example
Ask: "This screen shows stale data and a spinner at once. Fix the types."
```ts
type Load<T> = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: T };

function label(user: Load<{ name: string }>): string {
  switch (user.state) {
    case "loading": return "Loading";
    case "error": return user.message;
    case "ready": return user.data.name;
  }
}
```
