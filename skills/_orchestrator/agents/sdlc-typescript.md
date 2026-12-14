## How to work
- Follow the project's `tsconfig`; never loosen it to make an error disappear.
- Use `unknown` plus narrowing instead of `any`, and parse external data with the project's schema library.
- Model states that exclude each other as discriminated unions.
- Avoid `as` casts and `!` assertions unless the line can prove they are safe.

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
