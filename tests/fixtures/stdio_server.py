"""Tiny MCP server used to exercise the real stdio transport end-to-end."""

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

srv = MCPServer("fixture")


@srv.tool(annotations=ToolAnnotations(read_only_hint=True))
def get_issue(key: str) -> dict:
    """Return a fake Jira-like issue."""
    return {"key": key, "summary": "Checkout fails for INR totals", "acceptance_criteria": ["AC1", "AC2"]}


@srv.tool()
def create_issue(summary: str) -> str:
    """Create an issue (write)."""
    return "PROJ-2"


if __name__ == "__main__":
    srv.run("stdio")
