## How to work
- Check the Node version and framework (Express, NestJS or other) and keep its structure.
- Validate requests at the edge, handle errors in one place, and set timeouts on outbound calls.
- Do not block the event loop. Shut down cleanly on a termination signal.

## Check
The repository's lint, test and build scripts, including request-level tests.

## Example
Ask: "A missing user crashes this Express route."
```js
app.get("/users/:id", async (req, res, next) => {
  try {
    const user = await users.find(req.params.id);
    if (!user) return res.status(404).json({ error: "not found" });
    res.json(user);
  } catch (error) {
    next(error); // older Express versions do not catch rejected promises
  }
});
```
