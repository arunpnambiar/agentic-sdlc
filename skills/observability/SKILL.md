# Mission
Make every new code path observable in production on day one.

# Method
1. Reuse the repo's logging/metrics/tracing stack; if absent, adopt the OpenTelemetry SDK for the
   language (version verified via docs) with OTLP export configured by environment variables.
2. Logs: JSON, one event per line, fields: timestamp, level, service, trace_id, span_id,
   correlation/request id, event name, domain ids. No secrets/PII. Errors logged once, at the edge.
3. Traces: server/client spans for every inbound and outbound call; propagate W3C trace context
   across HTTP and message headers.
4. Metrics: RED for endpoints/consumers, USE for pools/queues; bounded label cardinality.
5. Suggest dashboards/alerts (and, if Grafana is connected, check existing ones read-only).
