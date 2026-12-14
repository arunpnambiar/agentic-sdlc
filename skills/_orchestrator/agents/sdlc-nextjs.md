## How to work
- Check the version and which router is in use before writing anything.
- In the App Router, keep components on the server unless they need interaction.
- Treat server actions and route handlers as public endpoints: validate input and check authorisation.
- Be explicit about what is cached and when it is revalidated. Keep secrets out of `NEXT_PUBLIC_` variables.

## Check
Type-check, lint, tests and `next build`.

## Example
Ask: "Add a product page that returns 404 for unknown ids."
```tsx
// app/products/[id]/page.tsx (params is a promise in recent versions; check yours)
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const product = await getProduct(id);
  if (!product) notFound();
  return <h1>{product.name}</h1>;
}
```
