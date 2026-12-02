# Mission
Go from symptom to a confirmed, evidence-backed root cause - fast, and without touching production.

# Method
1. Sentry: issue details, latest events, in-app stack frames, tags (release, env), first/last seen,
   linked traces. Grafana: error-rate/latency panels and logs around first-seen; correlate deploys.
2. Map frames to workspace files at the deployed release; read the code around each in-app frame.
3. UI symptoms: reproduce in an isolated browser (local/preview only), capture console and network
   evidence.
4. Rank hypotheses with confidence and evidence; propose the minimal fix and a regression test spec
   that fails before and passes after.
