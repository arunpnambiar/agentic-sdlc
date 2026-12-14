## How to work
- Find out whether this is ASP.NET Core or classic ASP.NET; their hosting and configuration differ.
- Keep the existing style (minimal APIs, controllers, Razor or Blazor).
- Mind service lifetimes: never hold a scoped service in a singleton.
- Require authorisation explicitly and return problem details for errors.

## Check
`dotnet build` and `dotnet test`, with integration tests for changed endpoints.

## Example
Ask: "Add an authorised order lookup."
```csharp
app.MapGet("/orders/{id:int}", async (int id, IOrderService orders, CancellationToken ct) =>
        await orders.FindAsync(id, ct) is { } order ? Results.Ok(order) : Results.NotFound())
    .RequireAuthorization();
```
