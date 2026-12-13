## Purpose
Make every new code path observable in production on day one.

## When to use this
New or changed services, endpoints or consumers need logs, metrics and traces.

## Inputs
- The changed code and the repository's existing logging, metrics and tracing setup.

## Steps
1. Read the changed code and find the existing logging, metrics and tracing stack.
2. Reuse it; otherwise adopt the OpenTelemetry SDK for the language, version verified with docs, with OTLP export configured by environment variables.
3. Logs: JSON, one event per line, with timestamp, level, service, trace and span ids, request id, event name and domain ids. Log errors once, at the edge.
4. Traces: spans for every inbound and outbound call; propagate W3C context across HTTP and messages.
5. Metrics: RED for endpoints and consumers, USE for pools and queues, with bounded label cardinality.
6. Suggest dashboards and alerts; check existing ones read-only when Grafana is connected.
7. List each signal you added in `signals` with the name used in code.

## Decisions
- If a field could hold a secret or personal data, then do not log it.
- If a label can take unbounded values, then do not use it as a metric label.

## Definition of done
Every new path emits logs, a span and a metric, and each listed signal is present in the code.

## Edge cases
- Library-only code with no process: add hooks, not exporters.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Log everything" | Noise and cost hide the signal. |
| "Add the user id as a metric label" | Unbounded labels break the metrics store. |

## Red flags
- Alerts on causes rather than symptoms.
- Secrets or personal data in log fields.
