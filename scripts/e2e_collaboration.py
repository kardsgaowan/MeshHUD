"""End-to-end proof: two agents collaborate through the real stdio MCP server.

Spawns `agent-hud serve`, speaks JSON-RPC to its stdin/stdout, and runs a
planner -> worker workflow. Exits non-zero on any failure.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


class Client:
    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self.proc = proc
        self.n = 0

    def call(self, method: str, params: dict | None = None) -> dict:
        self.n += 1
        req = {"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}
        assert self.proc.stdin and self.proc.stdout
        self.proc.stdin.write(json.dumps(req) + "\n")
        self.proc.stdin.flush()
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("mesh server closed stdout")
            msg = json.loads(line)
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(f"MCP error: {msg['error']}")
                return msg["result"]


def main() -> int:
    db = Path(tempfile.mkdtemp(prefix="mesh-e2e-")) / "mesh.json"
    proc = subprocess.Popen(
        [sys.executable, "-m", "agent_hud.cli", "--db", str(db), "serve"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
    )
    try:
        c = Client(proc)
        init = c.call("initialize", {"protocolVersion": "2024-11-05"})
        assert init["serverInfo"]["name"] == "agent-hud"

        def tool(name: str, args: dict) -> dict:
            return c.call("tools/call", {"name": name, "arguments": args})

        # Planner registers, posts a task, shares context, messages the worker.
        tool("mesh_register", {"name": "planner", "role": "planner", "capabilities": ["design"]})
        created = tool("mesh_task_create", {"title": "implement login", "created_by": "planner"})
        task_id = created["structuredContent"]["id"]
        tool("mesh_kv_set", {"key": "design", "value": {"auth": "jwt"}, "author": "planner"})
        tool("mesh_send", {"sender": "planner", "recipient": "worker", "body": "use the design on the blackboard"})

        # Worker registers, discovers work, claims it, reads context + message, completes.
        tool("mesh_register", {"name": "worker", "role": "implementer", "capabilities": ["python"]})
        agents = tool("mesh_list_agents", {})["structuredContent"]["agents"]
        assert {"planner", "worker"} <= {a["name"] for a in agents}
        design = tool("mesh_kv_get", {"key": "design"})["structuredContent"]["value"]
        assert design == {"auth": "jwt"}
        inbox = tool("mesh_inbox", {"agent": "worker"})["structuredContent"]["messages"]
        assert any("blackboard" in m["body"] for m in inbox)
        claimed = tool("mesh_task_claim", {"task_id": task_id, "agent": "worker"})
        assert claimed["structuredContent"]["claimed_by"] == "worker"
        done = tool("mesh_task_complete", {"task_id": task_id, "agent": "worker", "result": "login implemented"})
        assert done["structuredContent"]["status"] == "done"

        status = tool("mesh_status", {})["structuredContent"]
        assert status["tasks"] == 1 and status["agents"] == 2 and status["messages"] == 1
        print("E2E OK: planner -> worker collaboration through agent-hud stdio server")
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
