"""E2E proof: an upstream MCP server is discovered and its tool is proxied."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="mesh-upstream-"))
    config = tmp / "upstreams.json"
    config.write_text(
        json.dumps(
            {
                "upstreams": [
                    {"name": "echo", "command": [sys.executable, "-m", "examples.echo_server"]}
                ]
            }
        ),
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [sys.executable, "-m", "meshweave.cli", "--config", str(config), "serve"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
    )
    try:
        n = 0

        def call(method: str, params: dict | None = None) -> dict:
            nonlocal n
            n += 1
            assert proc.stdin and proc.stdout
            proc.stdin.write(
                json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params or {}}) + "\n"
            )
            proc.stdin.flush()
            while True:
                line = proc.stdout.readline()
                if not line:
                    raise RuntimeError("server closed stdout; stderr=" + str(proc.stderr.read() if proc.stderr else ""))
                msg = json.loads(line)
                if msg.get("id") == n:
                    if "error" in msg:
                        raise RuntimeError(str(msg["error"]))
                    return msg["result"]

        call("initialize", {"protocolVersion": "2024-11-05"})
        tools = call("tools/list", {})["tools"]
        names = [t["name"] for t in tools]
        assert "ext_echo" in names, names
        result = call("tools/call", {"name": "ext_echo", "arguments": {"text": "federated hello"}})
        assert result["content"][0]["text"] == "federated hello", result
        upstreams = call("tools/call", {"name": "mesh_upstreams", "arguments": {}})
        assert "echo" in json.dumps(upstreams)
        print("E2E OK: upstream tool discovered and proxied as ext_echo")
        print(json.dumps(upstreams, ensure_ascii=False, indent=2))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
