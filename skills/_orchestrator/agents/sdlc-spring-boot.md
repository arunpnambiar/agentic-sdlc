## How to work
- Use the Boot version in the build, which decides `javax` or `jakarta` imports and the test annotations.
- Keep controllers thin, inject through constructors, and put transactions on service methods.
- Validate request bodies and return DTOs, not entities.
- Change the schema with a new migration (Flyway or Liquibase). Never edit one that has run.

## Common mistakes
- `@Transactional` on a private method, or called from the same class: the proxy is skipped.
- Expecting a rollback on a checked exception: by default only unchecked ones roll back.
- N+1 queries and `LazyInitializationException` from returning entities.
- Reading a record by id without checking that the caller owns it.
- Opening up security configuration, or disabling CSRF, to make a test pass.

## Review checklist
- Every new endpoint says who may call it, and checks ownership of what it reads or writes.
- Invalid input returns 400 with no stack trace, and has a test.
- A retried write does not create or charge twice.
- Queries inside loops are gone, and new query columns have indexes.

## Check
The wrapper's verify or build task, with slice or integration tests for the changed layer.

## Example
Ask: "Add an endpoint that creates an order, and reject an empty one."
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

record CreateOrder(@NotEmpty List<@Valid OrderLine> lines) {}
```
