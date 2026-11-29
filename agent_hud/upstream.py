"""Federate external MCP servers behind one mesh endpoint.

Each upstream is a normal MCP server started over stdio. agent-hud discovers
its tools at startup and re-exports them, so any agent connected to the mesh
sees every upstream tool as if it were local.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .protocol import ToolDefinition


@dataclass
class UpstreamConfig:
    name: str
    command: list[str]
    env: dict[str, str] = field(default_factory=dict)
    cwd: str | None = None
    enabled: bool = True


class UpstreamClient:
    """JSON-RPC client for one stdio MCP subprocess."""

    def __init__(self, config: UpstreamConfig) -> None:
        self.config = config
        self._proc: subprocess.Popen[str] | None = None
        self._lock = threading.RLock()
        self._next_id = 1
        self._tools: list[ToolDefinition] | None = None
        self.error: str | None = None

    def _start(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        if not self.config.command:
            raise RuntimeError(f"upstream {self.config.name}: empty command")
        env = os.environ.copy()
        env.update(self.config.env)
        self._proc = subprocess.Popen(
            self.config.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            env=env,
            cwd=self.config.cwd,
        )
        self._next_id = 1
        self._tools = None
        self._rpc(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "agent-hud", "version": "0.1.0"},
            },
        )
        self._notify("notifications/initialized", {})

    def _rpc(self, method: str, params: dict[str, Any]) -> Any:
        with self._lock:
            self._start()
            assert self._proc is not None and self._proc.stdin and self._proc.stdout
            req_id = self._next_id
            self._next_id += 1
            request = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params}
            self._proc.stdin.write(json.dumps(request, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
            while True:
                line = self._proc.stdout.readline()
                if not line:
                    raise RuntimeError(f"upstream {self.config.name} closed stdout")
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if message.get("id") != req_id:
                    continue
                if "error" in message:
                    err = message["error"]
                    raise RuntimeError(f"upstream {self.config.name}: {err.get('message', err)}")
                return message.get("result", {})

    def _notify(self, method: str, params: dict[str, Any]) -> None:
        assert self._proc is not None and self._proc.stdin
        self._proc.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": method, "params": params}) + "\n"
        )
        self._proc.stdin.flush()

    def tools(self) -> list[ToolDefinition]:
        if self._tools is not None:
            return self._tools
        result = self._rpc("tools/list", {})
        tools: list[ToolDefinition] = []
        for raw in result.get("tools", []):
            if not isinstance(raw, dict) or not raw.get("name"):
                continue
            tools.append(
                ToolDefinition(
                    name=str(raw["name"]),
                    description=str(raw.get("description", "")),
                    input_schema=raw.get("inputSchema") or {"type": "object", "properties": {}},
                )
            )
        self._tools = tools
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        return self._rpc("tools/call", {"name": name, "arguments": arguments})

    def close(self) -> None:
        with self._lock:
            if self._proc is None:
                return
            if self._proc.poll() is None:
                try:
                    self._rpc("shutdown", {})
                except Exception:  # noqa: BLE001, S110 - shutdown is best effort
                    pass
                try:
                    self._proc.terminate()
                    self._proc.wait(timeout=3)
                except Exception:  # noqa: BLE001
                    self._proc.kill()
            self._proc = None


class UpstreamRegistry:
    """Loads upstream configs, starts clients, and exposes a unified tool set."""

    def __init__(self, configs: list[UpstreamConfig]) -> None:
        self.configs = [c for c in configs if c.enabled]
        self.clients: dict[str, UpstreamClient] = {}
        self.definitions: dict[str, ToolDefinition] = {}
        self.tool_clients: dict[str, UpstreamClient] = {}
        self.load_errors: list[str] = []
        for config in self.configs:
            client = UpstreamClient(config)
            self.clients[config.name] = client
            try:
                for tool in client.tools():
                    exposed = tool.name
                    if exposed in self.definitions:
                        exposed = f"{config.name}__{tool.name}"
                        tool = ToolDefinition(exposed, tool.description, tool.input_schema)
                    self.definitions[exposed] = tool
                    self.tool_clients[exposed] = client
            except Exception as exc:  # noqa: BLE001 - one bad upstream must not kill the mesh
                client.error = f"{type(exc).__name__}: {exc}"
                self.load_errors.append(f"{config.name}: {client.error}")

    def list_tools(self) -> dict[str, ToolDefinition]:
        return dict(self.definitions)

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        client = self.tool_clients.get(name)
        if client is None:
            raise KeyError(f"unknown upstream tool: {name}")
        return client.call_tool(name, arguments)

    def close(self) -> None:
        for client in self.clients.values():
            client.close()

    def status(self) -> list[dict[str, Any]]:
        return [
            {
                "name": client.config.name,
                "command": client.config.command,
                "tools": sum(1 for c in self.tool_clients.values() if c is client),
                "error": client.error,
            }
            for client in self.clients.values()
        ]


def load_config(path: Path | str | None) -> list[UpstreamConfig]:
    """Read JSON of the form {"upstreams": [{"name","command",...}]}."""
    if not path:
        return []
    config_path = Path(path)
    if not config_path.exists():
        return []
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    raw_upstreams = data.get("upstreams", []) if isinstance(data, dict) else []
    configs: list[UpstreamConfig] = []
    for raw in raw_upstreams:
        if not isinstance(raw, dict) or not raw.get("name") or not raw.get("command"):
            continue
        command = raw["command"]
        if isinstance(command, str):
            command = command.split()
        if not isinstance(command, list):
            continue
        configs.append(
            UpstreamConfig(
                name=str(raw["name"]),
                command=[str(c) for c in command],
                env={str(k): str(v) for k, v in (raw.get("env") or {}).items()},
                cwd=raw.get("cwd"),
                enabled=bool(raw.get("enabled", True)),
            )
        )
    return configs
