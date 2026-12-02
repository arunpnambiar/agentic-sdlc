"""Loader for ``mcp.json`` (the de-facto ``mcpServers`` format used by Claude, VS Code, Cursor).

Supports ``${VAR}`` and ``${VAR:-default}`` interpolation. A server whose required secrets are
missing is *disabled* (not crashed): skills that depend on it degrade gracefully and the
orchestrator reports the gap instead of hallucinating around it.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sdlc_factory.core.errors import ConfigError
from sdlc_factory.observability.logging import get_logger

log = get_logger(__name__)
_VAR = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


class MissingEnvError(KeyError):
    pass


def _interpolate(value: Any, env: dict[str, str]) -> Any:
    if isinstance(value, str):

        def sub(m: re.Match[str]) -> str:
            name, default = m.group(1), m.group(2)
            if name in env:
                return env[name]
            if default is not None:
                return default
            raise MissingEnvError(name)

        return _VAR.sub(sub, value)
    if isinstance(value, list):
        return [_interpolate(v, env) for v in value]
    if isinstance(value, dict):
        return {k: _interpolate(v, env) for k, v in value.items()}
    return value


class ServerConfig(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    type: Literal["http", "stdio"]
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None
    description: str = ""
    timeout_s: float = 60.0
    enabled: bool = True
    max_concurrency: int = 8

    @model_validator(mode="after")
    def _check_transport(self) -> ServerConfig:
        if self.type == "http" and not self.url:
            raise ValueError("http server requires 'url'")
        if self.type == "stdio" and not self.command:
            raise ValueError("stdio server requires 'command'")
        if (
            self.type == "http"
            and self.url
            and not self.url.startswith(("https://", "http://127.0.0.1", "http://localhost"))
        ):
            raise ValueError("remote MCP endpoints must use https (plain http only for loopback)")
        return self


class MCPConfig(BaseModel):
    servers: dict[str, ServerConfig]
    disabled: dict[str, str] = Field(default_factory=dict, description="server -> reason")

    @classmethod
    def load(cls, path: str | Path, env: dict[str, str] | None = None) -> MCPConfig:
        env = dict(os.environ if env is None else env)
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"cannot read MCP config {path}: {exc}") from exc
        servers_raw: dict[str, Any] = raw.get("mcpServers") or raw.get("servers") or {}
        servers: dict[str, ServerConfig] = {}
        disabled: dict[str, str] = {}
        for name, spec in servers_raw.items():
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name):
                raise ConfigError(f"invalid server name '{name}' (lowercase, digits, '-')")
            if spec.get("enabled") is False:
                disabled[name] = "disabled in config"
                continue
            try:
                servers[name] = ServerConfig.model_validate(_interpolate(spec, env))
            except MissingEnvError as exc:
                disabled[name] = f"missing env var {exc.args[0]}"
                log.warning("mcp_server_disabled", server=name, reason=disabled[name])
            except ValueError as exc:
                raise ConfigError(f"server '{name}': {exc}") from exc
        return cls(servers=servers, disabled=disabled)
