"""Minimal MCP JSON-RPC 2.0 protocol layer (stdio transport).

Implements the methods a tools-only MCP server needs:
  initialize -> capabilities
  notifications/initialized (no response)
  ping
  tools/list
  tools/call
  resources/list / resources/read (optional surface)
  shutdown

No third-party dependency: JSON-RPC over newline-delimited JSON on stdin/stdout.
"""
from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]

    def as_mcp(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


class JsonRpcError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


class MCPServer:
    """Tiny MCP server for JSON-RPC messages passed in as dicts."""

    def __init__(self, name: str = "meshweave", version: str = "0.1.0") -> None:
        self.name = name
        self.version = version
        self._tools: dict[str, tuple[ToolDefinition, Callable[[dict[str, Any]], Any]]] = {}
        self._resources: dict[str, Callable[[], str]] = {}

    def tool(self, definition: ToolDefinition, handler: Callable[[dict[str, Any]], Any]) -> None:
        self._tools[definition.name] = (definition, handler)

    def resource(self, uri: str, loader: Callable[[], str]) -> None:
        self._resources[uri] = loader

    def handle(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Handle one JSON-RPC message. Returns None for notifications."""
        if not isinstance(message, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": INVALID_REQUEST, "message": "Invalid Request"},
            }

        method = message.get("method")
        req_id = message.get("id")
        params = message.get("params") or {}

        # Notifications have no id -> no response.
        if req_id is None:
            return None

        try:
            result = self._dispatch(method, params)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except JsonRpcError as exc:
            error: dict[str, Any] = {"code": exc.code, "message": exc.message}
            if exc.data is not None:
                error["data"] = exc.data
            return {"jsonrpc": "2.0", "id": req_id, "error": error}
        except Exception as exc:  # noqa: BLE001 - keep the MCP channel alive
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": INTERNAL_ERROR, "message": str(exc)},
            }

    def _dispatch(self, method: Any, params: Any) -> Any:
        if not isinstance(method, str):
            raise JsonRpcError(INVALID_REQUEST, "method must be a string")
        if not isinstance(params, dict):
            params = {}

        if method == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {"listChanged": False}, "resources": {}},
                "serverInfo": {"name": self.name, "version": self.version},
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": [d.as_mcp() for d, _ in self._tools.values()]}
        if method == "tools/call":
            name = params.get("name")
            if name not in self._tools:
                raise JsonRpcError(INVALID_PARAMS, f"unknown tool: {name}")
            arguments = params.get("arguments") or {}
            if not isinstance(arguments, dict):
                raise JsonRpcError(INVALID_PARAMS, "arguments must be an object")
            result = self._tools[name][1](arguments)
            if isinstance(result, ToolResult):
                return result.as_mcp()
            return {"content": [{"type": "text", "text": _stringify(result)}]}
        if method == "resources/list":
            return {
                "resources": [
                    {"uri": uri, "name": uri, "mimeType": "application/json"}
                    for uri in self._resources
                ]
            }
        if method == "resources/read":
            uri = params.get("uri")
            if uri not in self._resources:
                raise JsonRpcError(INVALID_PARAMS, f"unknown resource: {uri}")
            return {"contents": [{"uri": uri, "text": self._resources[uri]()}]}
        if method == "shutdown":
            return {}
        raise JsonRpcError(METHOD_NOT_FOUND, f"method not found: {method}")

    def run_stdio(self, stdin=None, stdout=None) -> None:
        """Block, reading newline-delimited JSON-RPC from stdin."""
        inp = stdin or sys.stdin
        out = stdout or sys.stdout
        for line in inp:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                response = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": PARSE_ERROR, "message": "Parse error"},
                }
            else:
                response = self.handle(message)
            if response is not None:
                out.write(json.dumps(response, ensure_ascii=False) + "\n")
                out.flush()


@dataclass
class ToolResult:
    """MCP tools/call result with optional structured content."""

    text: str
    structured: dict[str, Any] | None = None
    is_error: bool = False

    def as_mcp(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "content": [{"type": "text", "text": self.text}],
            "isError": self.is_error,
        }
        if self.structured is not None:
            result["structuredContent"] = self.structured
        return result


def _stringify(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)
