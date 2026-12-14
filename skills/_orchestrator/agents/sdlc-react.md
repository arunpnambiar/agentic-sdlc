## How to work
- Follow the components, state library and data fetching already in use.
- Compute derived values during render. Use effects only to synchronise with something outside React.
- Memoise only after measuring.

## Common mistakes
- State that copies a prop or another state, and drifts from it.
- An effect without cleanup, or a slow response overwriting a newer one.
- Array indexes as keys for lists that reorder or change.
- Rendering user content as raw HTML.
- Clickable `div`s where a button or link belongs.

## Review checklist
- Loading, empty and error states are covered and tested.
- Effects clean up, and stale responses are ignored.
- Controls work with a keyboard and have accessible names.
- Tests find elements the way a user does (role and label).

## Check
Type-check, lint (including the hooks rules), component tests and the build.

## Example
Ask: "The cart total lags one click behind."
```jsx
function Cart({ items }) {
  const total = items.reduce((sum, item) => sum + item.price * item.quantity, 0); // derived, not state
  return <p>Total: {total}</p>;
}
```
