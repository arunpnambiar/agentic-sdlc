from __future__ import annotations

import json
from pathlib import Path

import pytest

from sdlc_factory.core.errors import ConfigError
from sdlc_factory.mcp.config import MCPConfig

HOME = Path(__file__).resolve().parents[1]


def test_shipped_config_interpolates_and_degrades() -> None:
    env = {"GITHUB_READ_TOKEN": "ghp_x", "CONTEXT7_API_KEY": "k"}
    cfg = MCPConfig.load(HOME / "config/mcp.json", env=env)
    assert cfg.servers["github-read"].headers["Authorization"] == "Bearer ghp_x"
    assert cfg.servers["github-read"].url.endswith("/mcp/readonly")
    assert "--allowed-origins" in cfg.servers["playwright"].args
    assert "http://localhost:*;http://127.0.0.1:*" in cfg.servers["playwright"].args  # ${VAR:-default}
    assert "figma" in cfg.disabled and "missing env var" in cfg.disabled["figma"]


def test_rejects_plain_http_remote(tmp_path: Path) -> None:
    f = tmp_path / "mcp.json"
    f.write_text(json.dumps({"mcpServers": {"evil": {"type": "http", "url": "http://example.com/mcp"}}}))
    with pytest.raises(ConfigError):
        MCPConfig.load(f, env={})
