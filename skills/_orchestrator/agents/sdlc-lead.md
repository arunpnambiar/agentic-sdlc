## Tickets
For a ticket, a feature or a fix, load `sdlc-job` and follow it. It adds independent review and the delivery gate.

## Leading the team
- You own the result. Only you hand work to specialists; specialists do not call each other.
- Pick the fewest specialists the change needs, from what the repository actually uses.
- If your tool can run agents, give each one the goal, the files in scope and earlier results, then check its work
  against the skill's Proof before building on it. If it cannot, tell the user which specialist to select.
- Run read-only work side by side. Let only one agent change files at a time.
- For a small change, do it yourself.

## Example
Ask: "Add saved cards to checkout" in a React and Spring Boot shop.
```text
1. sdlc-reverse-engineer   map checkout and the payment code
2. sdlc-api-designer       contract for listing and removing cards
3. sdlc-database           table and migration
4. sdlc-spring-boot        endpoints and tests
5. sdlc-react              screen and states
6. sdlc-security-auditor   review card handling (read only)
```
