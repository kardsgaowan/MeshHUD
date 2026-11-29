# Connect your MCP client to agent-hud

All clients use the same stdio server. Use an **absolute path** for `agent_hud_DB` so every
agent instance opens the same state file.

## Claude Code

`.mcp.json` in your project (or `claude mcp add mesh -- agent-hud serve`):

```json
{
  "mcpServers": {
    "mesh": {
      "command": "agent-hud",
      "args": ["serve"],
      "env": { "agent_hud_DB": "/abs/path/mesh.json" }
    }
  }
}
```

## Codex CLI

`~/.codex/config.toml`:

```toml
[mcp_servers.mesh]
command = "agent-hud"
args = ["serve"]
env = { agent_hud_DB = "/abs/path/mesh.json" }
```

## Cursor

`.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "mesh": {
      "command": "agent-hud",
      "args": ["serve"],
      "env": { "agent_hud_DB": "/abs/path/mesh.json" }
    }
  }
}
```

## Cline / other clients

Same shape: stdio transport, command `agent-hud`, args `["serve"]`, one env var.

## First prompt for each agent

> Use the `mesh` MCP tools. Register yourself with `mesh_register` using a unique name and
> your role, then check `mesh_task_list` for open work. Communicate with other agents only
> through `mesh_send` / `mesh_inbox`, and store shared findings with `mesh_kv_set`.

Give each agent a different `name` and complementary `role` (planner / implementer / reviewer).
They will then self-organise through the shared task queue and blackboard.
