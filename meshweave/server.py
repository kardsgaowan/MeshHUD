"""The mesh MCP server: shared collaboration tools + federated upstream tools."""
from __future__ import annotations

import json
from typing import Any

from .protocol import MCPServer, ToolDefinition, ToolResult, _stringify
from .store import MeshStore
from .upstream import UpstreamRegistry


def _obj(props: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": props or {}}
    if required:
        schema["required"] = required
    return schema


S = {"type": "string"}
B = {"type": "boolean"}
A = {"type": "array", "items": {"type": "string"}}


def build_server(store: MeshStore, upstream: UpstreamRegistry | None = None) -> MCPServer:
    """Construct an MCPServer with all mesh + upstream tools registered."""
    server = MCPServer(name="meshweave", version="0.1.0")
    upstream = upstream or UpstreamRegistry([])

    def define(name: str, description: str, schema: dict[str, Any], handler) -> None:
        server.tool(ToolDefinition(name, description, schema), handler)

    # ---------------- agents ----------------
    define(
        "mesh_register",
        "Register or heartbeat this agent in the mesh. Call this first with your name and role.",
        _obj(
            {
                "name": {**S, "description": "Unique agent name, e.g. 'claude-code' or 'codex-1'."},
                "role": {**S, "description": "Short role, e.g. 'planner', 'implementer', 'reviewer'."},
                "capabilities": {**A, "description": "Optional capability tags."},
            },
            ["name"],
        ),
        lambda a: ToolResult(
            f"agent {a['name']} registered",
            store.heartbeat(a["name"], a.get("role", ""), a.get("capabilities")),
        ),
    )
    define(
        "mesh_list_agents",
        "List all agents currently known to the mesh with their roles and capabilities.",
        _obj(),
        lambda a: ToolResult(
            _stringify(store.list_agents()),
            {"agents": store.list_agents()},
        ),
    )

    # ---------------- tasks ----------------
    define(
        "mesh_task_create",
        "Create a shared task. Other agents can discover and claim it.",
        _obj(
            {
                "title": {**S, "description": "Short task title."},
                "description": {**S, "description": "Detailed instructions."},
                "created_by": S,
                "assign_to": {**S, "description": "Optional agent name to assign directly."},
            },
            ["title"],
        ),
        lambda a: _wrap(
            lambda: store.create_task(
                a["title"],
                a.get("description", ""),
                a.get("created_by", ""),
                a.get("assign_to", ""),
            ),
            "task created",
        ),
    )
    define(
        "mesh_task_list",
        "List shared tasks. Filter by status (open/claimed/done/failed) or claimed_by.",
        _obj({"status": S, "claimed_by": S}),
        lambda a: ToolResult(
            _stringify(store.list_tasks(a.get("status"), a.get("claimed_by"))),
            {"tasks": store.list_tasks(a.get("status"), a.get("claimed_by"))},
        ),
    )
    define(
        "mesh_task_claim",
        "Atomically claim an open task so no other agent duplicates the work.",
        _obj({"task_id": S, "agent": S}, ["task_id", "agent"]),
        lambda a: _wrap(lambda: store.claim_task(a["task_id"], a["agent"]), "task claimed"),
    )
    define(
        "mesh_task_complete",
        "Mark a task done or failed and attach the result for other agents.",
        _obj(
            {"task_id": S, "agent": S, "result": S, "failed": B},
            ["task_id", "agent"],
        ),
        lambda a: _wrap(
            lambda: store.complete_task(
                a["task_id"], a["agent"], a.get("result", ""), bool(a.get("failed", False))
            ),
            "task updated",
        ),
    )
    define(
        "mesh_task_cancel",
        "Cancel a task.",
        _obj({"task_id": S}, ["task_id"]),
        lambda a: _wrap(lambda: store.cancel_task(a["task_id"]), "task cancelled"),
    )

    # ---------------- messages ----------------
    define(
        "mesh_send",
        "Send a message to another agent, or broadcast to all with recipient '*'.",
        _obj(
            {
                "sender": S,
                "recipient": {**S, "description": "Agent name or '*' for broadcast."},
                "body": S,
            },
            ["sender", "recipient", "body"],
        ),
        lambda a: ToolResult(
            "message sent",
            store.send_message(a["sender"], a["recipient"], a["body"]),
        ),
    )
    define(
        "mesh_inbox",
        "Read messages addressed to you (or broadcast). Optionally only unread.",
        _obj(
            {
                "agent": S,
                "unread_only": B,
                "limit": {"type": "integer", "description": "Max messages (default 50)."},
            },
            ["agent"],
        ),
        lambda a: _wrap(
            lambda: {
                "messages": store.inbox(
                    a["agent"], bool(a.get("unread_only", False)), int(a.get("limit", 50))
                )
            },
            "inbox",
        ),
    )
    define(
        "mesh_ack",
        "Mark messages as read for this agent.",
        _obj(
            {"agent": S, "message_ids": A},
            ["agent"],
        ),
        lambda a: _wrap(
            lambda: {"acked": store.ack_messages(a["agent"], a.get("message_ids"))},
            "messages acknowledged",
        ),
    )

    # ---------------- blackboard ----------------
    define(
        "mesh_kv_set",
        "Write a shared key/value entry to the blackboard (findings, decisions, context).",
        _obj({"key": S, "value": {}, "author": S}, ["key", "value"]),
        lambda a: ToolResult(
            f"set {a['key']}",
            store.kv_set(a["key"], a["value"], a.get("author", "")),
        ),
    )
    define(
        "mesh_kv_get",
        "Read a value from the shared blackboard.",
        _obj({"key": S}, ["key"]),
        lambda a: ToolResult(
            _stringify(store.kv_get(a["key"])),
            {"key": a["key"], "value": store.kv_get(a["key"])},
        ),
    )
    define(
        "mesh_kv_list",
        "List all blackboard keys, optionally filtered by prefix.",
        _obj({"prefix": S}),
        lambda a: ToolResult(
            _stringify(store.kv_list(a.get("prefix", ""))),
            {"entries": store.kv_list(a.get("prefix", ""))},
        ),
    )
    define(
        "mesh_kv_delete",
        "Delete a blackboard key.",
        _obj({"key": S}, ["key"]),
        lambda a: ToolResult(
            "deleted" if store.kv_delete(a["key"]) else "not found",
            {"key": a["key"]},
        ),
    )

    # ---------------- introspection ----------------
    define(
        "mesh_status",
        "Get mesh status: counts of agents, tasks, messages, blackboard keys, upstreams.",
        _obj(),
        lambda a: ToolResult(
            _stringify(store.snapshot()),
            {**store.snapshot(), "upstreams": upstream.status()},
        ),
    )
    define(
        "mesh_upstreams",
        "List federated upstream MCP servers and their tool counts / errors.",
        _obj(),
        lambda a: ToolResult(_stringify(upstream.status()), {"upstreams": upstream.status()}),
    )
    define(
        "mesh_wait",
        "Poll until a task reaches a terminal state (done/failed/cancelled) or timeout.",
        _obj(
            {
                "task_id": S,
                "timeout_seconds": {"type": "integer", "description": "Max wait (default 30)."},
                "interval_seconds": {"type": "number", "description": "Poll interval (default 1)."},
            },
            ["task_id"],
        ),
        lambda a: _wait_tool(store, a),
    )

    # ---------------- upstream tools ----------------
    for name, definition in upstream.list_tools().items():
        # Prefix upstream tools to avoid colliding with mesh tools.
        exposed_name = name if name.startswith("mesh_") else f"ext_{name}"
        exposed = ToolDefinition(
            exposed_name,
            f"[upstream] {definition.description}",
            definition.input_schema,
        )

        def make_handler(orig_name: str, client_call):
            def handler(args: dict[str, Any]) -> ToolResult:
                try:
                    result = client_call(orig_name, args)
                except Exception as exc:  # noqa: BLE001 - surface upstream failures to the agent
                    return ToolResult(f"upstream error: {exc}", is_error=True)
                if isinstance(result, dict) and "content" in result:
                    text = "\n".join(
                        c.get("text", "") for c in result["content"] if isinstance(c, dict)
                    )
                    return ToolResult(text or _stringify(result), result)
                return ToolResult(_stringify(result), result if isinstance(result, dict) else None)

            return handler

        server.tool(exposed, make_handler(name, upstream.call))

    # resources for easy introspection by MCP clients that support them
    def state_resource() -> str:
        return json.dumps(
            {
                "tasks": store.list_tasks(),
                "agents": store.list_agents(),
                "blackboard": store.kv_list(),
            },
            ensure_ascii=False,
            indent=2,
        )

    server.resource("mesh://state", state_resource)
    return server


def _wrap(fn, success_text: str) -> ToolResult:
    try:
        result = fn()
    except (KeyError, ValueError) as exc:
        return ToolResult(str(exc), is_error=True)
    return ToolResult(success_text, result if isinstance(result, dict) else None)


def _wait_tool(store: MeshStore, args: dict[str, Any]) -> ToolResult:
    import time

    task_id = args["task_id"]
    timeout = int(args.get("timeout_seconds", 30))
    interval = float(args.get("interval_seconds", 1))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        task = store.get_task(task_id)
        if task and task["status"] in {"done", "failed", "cancelled"}:
            return ToolResult(_stringify(task), {"task": task})
        time.sleep(interval)
    return ToolResult(f"timeout waiting for {task_id}", {"task_id": task_id}, is_error=True)
