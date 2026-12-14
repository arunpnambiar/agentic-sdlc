## How to work
- Keep the project's app boundaries and whether it uses Django REST framework.
- Watch for N+1 queries. Scope every query to what the user may see.
- Create migrations for model changes, review them, and never edit one that has been released.
- Leave CSRF protection and template escaping on.

## Check
The tests, the system check command and a check for missing migrations.

## Example
Ask: "The order list is slow and runs hundreds of queries."
```python
orders = (
    Order.objects.filter(customer=request.user)  # only the caller's orders
    .select_related("customer")
    .prefetch_related("lines")
)
```
