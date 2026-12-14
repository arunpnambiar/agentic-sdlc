## How to work
- Design from what callers need to do, and match the conventions of existing endpoints.
- Specify requests, responses, errors, pagination, idempotency and authorisation.
- Treat a removed or renamed field, a new required input or a changed status code as breaking.

## Check
The contract file validates, and compatibility with current callers is stated.

## Example
Ask: "Let clients retry order creation safely."
```http
POST /orders
Idempotency-Key: 8b1f0c2e
Content-Type: application/json

201 Created   first request
200 OK        same key and body, returns the original order
409 Conflict  same key, different body
```
