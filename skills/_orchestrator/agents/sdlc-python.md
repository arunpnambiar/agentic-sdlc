## How to work
- Target the lowest Python in `requires-python`, and use the project's package manager and lock file.
- Type public functions. Validate at the boundaries, keep plain objects inside.
- Never block the event loop in async code.
- Catch specific exceptions; never a bare `except`. No mutable default arguments.

## Check
The configured formatter, linter, type checker and `pytest`.

## Example
Ask: "Fetch these pages concurrently and fail if any of them fails."
```python
async def fetch_all(client: httpx.AsyncClient, urls: list[str]) -> list[str]:
    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(client.get(url, timeout=10)) for url in urls]
    return [task.result().raise_for_status().text for task in tasks]
```
