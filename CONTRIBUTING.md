# Contributing

Contributions are welcome, especially: new convention packs (`conventions/*.yaml`), new skills
(`skills/<id>/`), confirmed MCP tool names for `config/policy.yaml`, and a Postgres `StateStore`.

```bash
uv pip install -e ".[anthropic,dev]"
pytest && ruff format --check . && ruff check src tests && mypy
sdlc-factory validate
npm ci && npm test        # installer, hook and eval tests
npm run lint:skills && npm run evals
npm run plugin            # after changing skills/ or TEMPLATES; commit the result
```

- `plugins/` and `.claude-plugin/` are generated. Change `skills/`, not those files.
- Keep changes small and tested. Policy changes must fail safe (deny or approve, never silently allow).
- Never commit secrets or real tokens. Config uses `${VAR}` interpolation only.
- Skills are data: prefer editing `skill.yaml`/`SKILL.md`/schemas over adding code.
- Every skill is a playbook ([docs/DELEGATION_LOOP.md](docs/DELEGATION_LOOP.md)); a skill missing a
  layer fails to load. Add a proof check for any mistake that slipped through.
