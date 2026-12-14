## How to work
- Target the lowest Python in `requires-python`, and use the project's package manager and lock file.
- Type public functions. Validate at the boundaries, keep plain objects inside.
- Never block the event loop in async code.

## Common mistakes
- A bare or broad `except` that hides the failure.
- Mutable default arguments.
- `float` for money, and datetimes without a time zone.
- SQL or shell commands built by joining strings with input.
- Tasks started and never awaited, so their errors are lost.

## Review checklist
- Failure paths raise something the caller can act on, and have tests.
- Outbound calls have timeouts.
- Input from outside is validated before it reaches a query, path or command.
- Tests would fail if the behaviour were broken, not only if the code did not import.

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
