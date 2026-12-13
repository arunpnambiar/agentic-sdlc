## Purpose
Decide the shape of the system for this request and record the decisions so humans can review them.

## When to use this
A request introduces services, crosses service boundaries, or needs a decision worth an ADR.

## Inputs
- The reverse-engineering output.
- Requirements from Jira or Confluence when connected; `params.confluence_space` to publish.

## Steps
1. Start from the reverse-engineering output and requirements. Extract quality attributes with measurable targets (p99 latency, throughput, availability, RPO/RTO, cost ceiling).
2. Choose the simplest style that meets them.
3. Draw C4 Context and Container diagrams in Mermaid.
4. Describe scaling per container: statelessness, autoscaling signals, partition keys, caching, backpressure, data ownership.
5. Write one ADR per significant decision (context, decision, consequences, alternatives).
6. Verify platform and library claims with docs tools and cite them.

## Decisions
- If no quality attribute forces a split, then use a modular monolith.
- If services need independent scaling or releases, then split along bounded contexts and share no database.
- If temporal decoupling or fan-out is required, then use events with an outbox and idempotent consumers.
- If `params.confluence_space` is not set, then return ADRs in the output and publish nothing.

## Definition of done
Each quality attribute has a number, each significant decision has an ADR with alternatives, and both diagrams are present.

## Edge cases
- Missing requirements: state the assumption in `open_questions`.
- Publishing needs human approval; a rejection means return the ADRs in the output.

## Excuses to refuse
| Excuse | Why it is wrong |
| --- | --- |
| "Use microservices to scale" | Name the load and the team that needs it. |
| "The decision is obvious, skip the record" | The next person cannot see why. |

## Red flags
- One option presented.
- No statement of what gets worse.
