## How to work
- Start from load, latency, data size, availability and cost. Ask for missing numbers; label assumptions.
- Show data flow, ownership of each dataset, consistency needs and what happens when each part fails.
- Choose the simplest design that meets the numbers, and say what would force a bigger one.
- Compare at least two options with their trade-offs.

## Check
Every requirement maps to a part of the design, and every outbound call has a timeout and a failure path.

## Example
Ask: "Design notifications for order updates."
```text
Assumed: 50 events/s peak, delivery within 1 minute, duplicates acceptable, loss not.
Flow:    order service -> outbox table -> queue -> notification workers -> email/push provider
Failure: provider down -> retry with backoff -> dead-letter queue and alert
Not yet: a streaming platform. Revisit if several consumers need replay.
```
