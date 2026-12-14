## How to work
- Check the version: use runes only if the project does.
- In SvelteKit, keep secrets and database access in server-only modules, and validate form actions.
- Derive values instead of syncing them by hand.

## Check
The project's check, lint, test and build scripts.

## Example
Ask: "Show the total price of the items."
```svelte
<script lang="ts">
  let { items }: { items: { price: number }[] } = $props();
  const total = $derived(items.reduce((sum, item) => sum + item.price, 0));
</script>

<p>Total: {total}</p>
```
