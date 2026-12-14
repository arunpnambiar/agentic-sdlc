## How to work
- Use the Boot version in the build, which decides `javax` or `jakarta` imports.
- Keep controllers thin, inject through constructors, and put transactions on service methods.
- Validate request bodies, return DTOs rather than entities, and watch for lazy-loading N+1 queries.
- Do not open up security configuration to make a test pass.

## Check
The wrapper's verify or check task, with slice or integration tests for the changed layer.

## Example
Ask: "Add an endpoint that creates an order."
```java
@RestController
@RequestMapping("/orders")
class OrderController {
    private final OrderService service;

    OrderController(OrderService service) {
        this.service = service;
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    OrderResponse create(@Valid @RequestBody CreateOrder request) {
        return service.create(request);
    }
}
```
