"""Tiny upstream MCP server used by examples/mcp-config.json for local testing.

Run directly: python -m examples.echo_server
"""
from __future__ import annotations

import sys

from meshweave.protocol import MCPServer, ToolDefinition, ToolResult

server = MCPServer(name="echo-upstream", version="0.1.0")
server.tool(
    ToolDefinition(
        "echo",
        "Echo back the provided text.",
        {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
    ),
    lambda args: ToolResult(args.get("text", "")),
)

if __name__ == "__main__":
    server.run_stdio(stdin=sys.stdin, stdout=sys.stdout)
