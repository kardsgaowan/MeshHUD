"""Tests for protocol, store, server and upstream federation."""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from agent_hud.cli import main
from agent_hud.protocol import MCPServer, ToolDefinition, ToolResult
from agent_hud.server import build_server
from agent_hud.store import MeshStore
from agent_hud.upstream import UpstreamRegistry


@pytest.fixture
def store(tmp_path: Path) -> MeshStore:
    return MeshStore(tmp_path / "mesh.json")


# ---------- protocol ----------

def test_protocol_initialize_and_tools_list():
    server = MCPServer()
    server.tool(
        ToolDefinition("echo", "echo text", {"type": "object", "properties": {"text": {"type": "string"}}}),
        lambda a: ToolResult(a.get("text", "")),
    )
    init = server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init and init["result"]["serverInfo"]["name"] == "agent-hud"

    tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert tools and tools["result"]["tools"][0]["name"] == "echo"

    call = server.handle(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "echo", "arguments": {"text": "hi"}}}
    )
    assert call and call["result"]["content"][0]["text"] == "hi"


def test_protocol_notification_returns_none():
    server = MCPServer()
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}) is None


def test_protocol_unknown_method_returns_error():
    server = MCPServer()
    result = server.handle({"jsonrpc": "2.0", "id": 9, "method": "nope", "params": {}})
    assert result and result["error"]["code"] == -32601


def test_protocol_stdio_roundtrip():
    server = MCPServer()
    server.tool(ToolDefinition("ping", "ping", {"type": "object"}), lambda a: ToolResult("pong"))
    out = io.StringIO()
    server.run_stdio(
        stdin=io.StringIO(
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"ping","arguments":{}}}\n'
        ),
        stdout=out,
    )
    assert json.loads(out.getvalue())["result"]["content"][0]["text"] == "pong"


# ---------- store ----------

def test_store_task_lifecycle(store: MeshStore):
    task = store.create_task("write docs", "write the README", "alice")
    assert task["status"] == "open"
    claimed = store.claim_task(task["id"], "bob")
    assert claimed["claimed_by"] == "bob"
    done = store.complete_task(task["id"], "bob", "README written")
    assert done["status"] == "done" and done["result"] == "README written"
    assert store.list_tasks("done")[0]["id"] == task["id"]


def test_store_claim_is_exclusive(store: MeshStore):
    task = store.create_task("one", created_by="alice")
    store.claim_task(task["id"], "bob")
    with pytest.raises(ValueError):
        store.claim_task(task["id"], "carol")


def test_store_messages_and_ack(store: MeshStore):
    store.send_message("alice", "bob", "hello")
    store.send_message("alice", "*", "broadcast")
    store.send_message("carol", "bob", "private")
    inbox = store.inbox("bob")
    assert len(inbox) == 3  # two direct + one broadcast
    assert store.ack_messages("bob", [inbox[0]["id"]]) == 1
    assert len(store.inbox("bob", unread_only=True)) == 2


def test_store_blackboard(store: MeshStore):
    store.kv_set("decision", {"use": "mcp"}, "alice")
    assert store.kv_get("decision") == {"use": "mcp"}
    assert "decision" in store.kv_list("dec")
    assert store.kv_delete("decision") is True


def test_store_persists_across_instances(store: MeshStore, tmp_path: Path):
    store.create_task("persisted", created_by="alice")
    other = MeshStore(tmp_path / "mesh.json")
    assert len(other.list_tasks()) == 1


# ---------- mesh server ----------

def test_mesh_tools_exposed(store: MeshStore):
    server = build_server(store, UpstreamRegistry([]))
    result = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
    names = {t["name"] for t in result["result"]["tools"]}
    for expected in ("mesh_register", "mesh_task_create", "mesh_task_claim", "mesh_send", "mesh_kv_set", "mesh_wait"):
        assert expected in names


def test_two_agents_collaborate_through_mesh(store: MeshStore):
    server = build_server(store, UpstreamRegistry([]))

    def call(name: str, args: dict) -> dict:
        res = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": name, "arguments": args}})
        assert res and "error" not in res, res
        return res["result"]

    call("mesh_register", {"name": "planner", "role": "plan"})
    call("mesh_register", {"name": "worker", "role": "implement"})
    created = call("mesh_task_create", {"title": "implement login", "created_by": "planner"})
    task_id = created["structuredContent"]["id"]
    call("mesh_send", {"sender": "planner", "recipient": "worker", "body": "start with auth.py"})
    call("mesh_kv_set", {"key": "design", "value": {"auth": "jwt"}, "author": "planner"})

    claimed = call("mesh_task_claim", {"task_id": task_id, "agent": "worker"})
    assert claimed["structuredContent"]["claimed_by"] == "worker"
    inbox = call("mesh_inbox", {"agent": "worker"})["structuredContent"]["messages"]
    assert any("auth.py" in m["body"] for m in inbox)
    assert call("mesh_kv_get", {"key": "design"})["structuredContent"]["value"] == {"auth": "jwt"}
    done = call("mesh_task_complete", {"task_id": task_id, "agent": "worker", "result": "done"})
    assert done["structuredContent"]["status"] == "done"


# ---------- CLI ----------

def test_cli_status_and_kv(tmp_path: Path, capsys):
    db = tmp_path / "mesh.json"
    assert main(["--db", str(db), "status"]) == 0
    assert "tasks" in capsys.readouterr().out
    assert main(["--db", str(db), "kv", "foo", "--set", '{"a":1}']) == 0
    assert main(["--db", str(db), "kv", "foo"]) == 0
    assert '"a": 1' in capsys.readouterr().out
