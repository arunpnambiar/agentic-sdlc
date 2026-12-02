# Contributing

Contributions are welcome, especially: new convention packs (`conventions/*.yaml`), new skills
(`skills/<id>/`), confirmed MCP tool names for `config/policy.yaml`, and a Postgres `StateStore`.

```bash
uv pip install -e ".[anthropic,dev]"
pytest && ruff format --check . && ruff check src tests && mypy
sdlc-factory validate
```

- Keep changes small and tested. Policy changes must fail safe (deny or approve, never silently allow).
- Never commit secrets or real tokens. Config uses `${VAR}` interpolation only.
- Skills are data: prefer editing `skill.yaml`/`SKILL.md`/schemas over adding code.
