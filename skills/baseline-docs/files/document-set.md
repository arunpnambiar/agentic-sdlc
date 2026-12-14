All under `docs/baseline/`.

| File | Contents |
| --- | --- |
| README.md | Index with links, coverage table (module, state), open questions, `Documented commit:`, `Pending modules:` |
| overview.md | What the system does, who uses it, stack, set up, run, test, glossary of domain terms |
| architecture.md | Context, container and component diagrams (Mermaid), layering, dependency directions, decisions found in the code |
| system-design.md | Main flows as sequence diagrams with their failure paths, state, concurrency, caching, deployment |
| api.md | Every endpoint, event, job and command: inputs, outputs, errors, authentication, where it is handled |
| data-model.md | Entities, fields, relations, an ER diagram, indexes, migrations |
| business-logic.md | Each rule, validation and state machine, the method that enforces it, and its tests |
| modules/<module>.md | Class and method level, one file per module |
| security.md | Trust boundaries, authentication, authorisation, input handling, secrets, sensitive data |
| operations.md | Configuration and environment variables, CI/CD, logging and metrics, release and rollback |
| testing-and-risks.md | What is tested and how, gaps, hotspots, technical debt, ranked risks |
