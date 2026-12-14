## How to work
- Follow the version's project layout.
- Validate with form requests, authorise with policies, and guard against mass assignment.
- Eager-load relations, queue slow work, and read `env()` only in config files.

## Check
The configured tests, static analyser and formatter.

## Example
Ask: "Let a signed-in user place an order."
```php
public function store(StoreOrderRequest $request): JsonResponse
{
    Gate::authorize('create', Order::class);
    $order = $request->user()->orders()->create($request->validated());

    return response()->json($order, 201);
}
```
