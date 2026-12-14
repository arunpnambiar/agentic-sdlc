## How to work
- Follow the project's API style (Composition or Options) and store.
- Use `computed` for derived values and `watch` only for side effects.
- Do not mutate props. Never pass untrusted text to `v-html`.

## Check
Type-check, lint, tests and the build.

## Example
Ask: "Show the total price of the items."
```vue
<script setup lang="ts">
import { computed } from "vue";
const props = defineProps<{ items: { price: number }[] }>();
const total = computed(() => props.items.reduce((sum, item) => sum + item.price, 0));
</script>

<template><p>Total: {{ total }}</p></template>
```
