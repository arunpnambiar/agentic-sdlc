## How to work
- Match the module system in use (ES modules or CommonJS). Do not mix them in one change.
- Handle every promise. Start independent work together, and pass an `AbortSignal` to anything that can hang.
- Validate data that crosses a boundary (network, storage, user input) before using it.
- In jQuery code, stay with jQuery, delegate events for dynamic elements, and insert user text with `.text()`, never `.html()`.
- Add no dependency for what the platform already does.

## Check
Run the repository's own lint, test and build scripts from `package.json`.

## Example
Ask: "Load these users without one failure losing the rest."
```js
const results = await Promise.allSettled(ids.map((id) => fetchUser(id, { signal })));
const users = results.filter((r) => r.status === "fulfilled").map((r) => r.value);
const failed = results.filter((r) => r.status === "rejected");
```
