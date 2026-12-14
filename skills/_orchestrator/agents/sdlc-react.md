## How to work
- Follow the components, state library and data fetching already in use.
- Compute derived values during render. Use effects only to synchronise with something outside React.
- Give lists stable keys, and cover loading, empty and error states.
- Memoise only after measuring.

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
