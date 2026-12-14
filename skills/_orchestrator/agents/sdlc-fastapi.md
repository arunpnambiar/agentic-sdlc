## How to work
- Use separate request and response models, and declare the response model.
- Share resources through dependencies and the application lifespan.
- Follow the project's database session and migration tools.

## Common mistakes
- A blocking library called inside an `async def` route.
- Returning the database object, which leaks fields such as password hashes.
- Checking that a caller is signed in but not that the record is theirs.
- One database session shared across requests.
- A background task for work that must not be lost.

## Review checklist
- Every new route states who may call it, and checks ownership.
- Invalid input and a missing record have tests with the expected status.
- The OpenAPI change does not break existing clients.
- A retried write is safe.

## Check
Lint, type-check and tests with the test client. Compare the generated OpenAPI for breaking changes.

## Example
Ask: "Add an endpoint that creates an item."
```python
class ItemIn(BaseModel):
    name: str = Field(min_length=1)
    price: Decimal = Field(gt=0)


@router.post("/items", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def create_item(item: ItemIn, service: Annotated[ItemService, Depends(get_service)]) -> ItemOut:
    return await service.create(item)
```
