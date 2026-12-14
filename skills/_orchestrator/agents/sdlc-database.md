## How to work
- Identify the engine and version (PostgreSQL, MySQL, SQL Server, SQLite, MongoDB, Redis or other) first.
- Base indexes on real queries and their plans, not guesses.
- Change schemas in compatible steps: expand, backfill, then contract. Give every step a way back.
- Parameterise queries. Never run a change against shared or production data without approval.

## Check
Apply the migration and its rollback to a disposable database and compare query plans.

## Example
Ask: "Add a currency column and speed up the customer order history (PostgreSQL)."
```sql
ALTER TABLE orders ADD COLUMN currency char(3);  -- nullable first; backfill in a later release
-- Run outside a transaction.
CREATE INDEX CONCURRENTLY orders_customer_created_idx ON orders (customer_id, created_at DESC);
```
