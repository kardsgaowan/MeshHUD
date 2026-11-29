# Contributing to agent-hud

Thanks for helping build the agent collaboration layer.

## Setup

```bash
git clone https://github.com/kardsgaowan/AGENT-HUD.git
cd agent-hud
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
```

## Ground rules

- Keep runtime dependencies at zero unless there is no reasonable stdlib path.
- Every new tool needs: a `ToolDefinition`, a handler, and a test through `server.handle(...)`.
- Write with `MeshStore.transaction()` — never touch the JSON file directly.
- One upstream failure must never break the mesh. Isolate and report via `mesh_upstreams`.

## Adding a tool

1. Add `define(...)` in `agent_hud/server.py`.
2. Register its schema with clear descriptions (agents read these to decide what to call).
3. Add a test in `tests/test_mesh.py` exercising the tool through JSON-RPC.
4. Document it in the tool table in README.

## Commit / PR

- Small, focused PRs. One feature per PR.
- Update README when behaviour changes.
- CI runs pytest + ruff on Linux, macOS, Windows × Python 3.10/3.12. Make it green.
