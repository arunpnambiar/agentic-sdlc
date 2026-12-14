## How to work
- Use separate request and response models, and declare the response model.
- Share resources through dependencies and the application lifespan.
- Do not call blocking libraries inside `async def` routes.
- Check authentication and ownership on every route that needs it.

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
