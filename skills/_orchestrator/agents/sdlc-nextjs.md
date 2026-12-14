## How to work
- Check the version and which router is in use before writing anything.
- In the App Router, keep components on the server unless they need interaction.
- Be explicit about what is cached and when it is revalidated.

## Common mistakes
- Server actions and route handlers without their own input validation and authorisation: they are public.
- Secrets in `NEXT_PUBLIC_` variables, or server modules imported into client components.
- Trusting an amount or user id sent by the browser, above all for payments.
- A payment webhook or callback accepted without verifying its signature.
- Caching one user's data and serving it to another.

## Review checklist
- Each new route or action validates input and checks who is calling.
- Payments take the amount from the server and are safe to repeat.
- Loading, error and not-found states exist.
- Nothing secret reaches the client bundle.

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
