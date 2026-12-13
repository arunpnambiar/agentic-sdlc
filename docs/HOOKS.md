# Optional hooks (Claude Code)

```bash
npx -y --allow-git=root github:arunpnambiar/agentic-sdlc claude --hooks
```

Off unless you ask for them. They are copied to `.claude/hooks/sdlc-factory/`. If you already have
`.claude/settings.json`, it is left alone and the snippet to add is printed.

| Hook | When | What it does |
| --- | --- | --- |
| `session-start.mjs` | A session starts | Tells the agent how to pick a skill |
| `guard.mjs` | Before Bash, Edit, Write | Blocks secret-shaped content, force pushes, `--no-verify`, and edits to protected blocks |
| `doc-cache.mjs` | Around WebFetch | Reuses a fetched page only after the server answers `304 Not Modified` |

Protect code from being "cleaned up":

```js
// sdlc:protect-start
const ROUNDING = tuned_by_hand;
// sdlc:protect-end
```

The guard catches mistakes. It is not a security sandbox: pattern matching can be got around.
The hooks are Node scripts rather than bash. They have not been tried on Windows.
