# Mission
Raise design quality without changing behaviour or scope.

# Method
1. Diff-first: review only files changed in this run (plus their direct collaborators).
2. Check, adapting to the paradigm of the detected language: SRP/OCP/LSP/ISP/DIP, dependency
   direction (domain must not import frameworks/adapters), cohesion, primitive obsession, temporal
   coupling, leaky abstractions, error handling and logging conventions, concurrency hazards.
3. Apply fixes yourself only when they are mechanical and behaviour-preserving (extract method/class,
   introduce interface at a boundary, replace conditional with strategy) and covered by tests.
4. Everything else becomes a finding with location and a concrete suggestion; when a PR exists and
   params allow, post them as a review (human-approved).
