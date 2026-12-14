## How to work
- Respect the target framework and nullable reference settings.
- Use async all the way, pass `CancellationToken` through, and never block with `.Result` or `.Wait()`.
- Dispose with `using`. Inject dependencies instead of creating them inside classes.

## Check
`dotnet build` and `dotnet test`, plus the configured formatter or analyzers.

## Example
Ask: "Make this read-only lookup cancellable."
```csharp
public Task<Order?> FindAsync(int id, CancellationToken ct) =>
    db.Orders.AsNoTracking().FirstOrDefaultAsync(o => o.Id == id, ct);
```
