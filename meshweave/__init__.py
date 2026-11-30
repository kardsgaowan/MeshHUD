"""meshweave: a federation bus that lets independent coding agents collaborate over MCP.

Any MCP client (Claude Code, Codex, Cursor, Cline, ...) connects to one stdio
server and gets: shared tasks, messages, a key/value blackboard, an agent
registry, and proxied tools from other MCP servers.
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
