# MeshHUD

> 精简版多 Agent HUD —— 保留协同，移除更新 / 订阅 / 局域网 / 远程。

**MeshHUD** 是基于自研 HUD 的精简启动器：双击 `MeshHUD.exe`，它会先把「更新、订阅、局域网、远程」四项功能的开关写死关闭，再启动 HUD 主程序。多 Agent 协同的核心能力完整保留。

`meshweave` is a small, dependency-free **MCP federation gateway + multi-agent collaboration layer**. Point Claude Code, Codex, Cursor, Cline or any MCP client at one stdio server and they instantly share:

- a **task queue** with atomic claim / complete (no two agents do the same work),
- an **inbox** for direct + broadcast messages between agents,
- a **blackboard** for decisions, findings and context,
- an **agent registry** so agents can discover each other's roles and capabilities,
- **federated tools** from other MCP servers, re-exported behind one namespace.

No cloud, no accounts, no vendor lock-in. State is one JSON file on your machine. Fits in a single terminal.

---

## Why

Coding agents are better in a pack — but they don't talk to each other. Each one has its own session, its own tools, its own blind spots. `meshweave` gives them a **shared plane** over the protocol they already speak (MCP), so:

- a planner can drop tasks that an implementer picks up;
- a reviewer can post findings to the blackboard that the implementer reads;
- two agents can coordinate without a human copy-pasting between windows;
- any MCP server you already use (filesystem, browser, DB) becomes available to all of them.

---

## Install

```bash
pip install meshweave
# or from source
pip install -e .
```

Requires Python 3.10+. Zero runtime dependencies.

### Windows exe (no Python needed)

Grab `MeshHUD.exe` from the [latest release](https://github.com/kardsgaowan/MeshHUD/releases/latest).
Put it in the same folder as the original HUD binaries (`Agent HUD.exe`,
`agent-hud-engine.exe`, `agent-hud-mcp.exe`) and double-click it. It disables four
features before launching the HUD:

| Feature | Switch forced OFF |
|---|---|
| 更新 / Update | `autoUpdate=false`, `updater.enabled=false`, `AGY_CLI_DISABLE_AUTO_UPDATE=1` |
| 订阅 / Subscription | `subscription.enabled=false`, `subscription.active=false` |
| 局域网 / LAN | `local-network.enabled.v1=false` |
| 远程 / Remote | `remote.sessions.enabled=false`, `remote.conversations=false` |

Switches are written to `%APPDATA%\Agent HUD\settings.json` on every launch — fully
reversible by deleting that file. Source: `launcher/build_launcher.py`.

The underlying MCP federation engine (task queue / messages / blackboard / federated
tools) is still available as `meshweave` CLI when needed.

---

## Add to your MCP client

Claude Code / Codex / Cursor / Cline — add one stdio server:

```json
{
  "mcpServers": {
    "mesh": {
      "command": "meshweave",
      "args": ["serve"],
      "env": { "meshweave_DB": "/absolute/path/to/mesh.json" }
    }
  }
}
```

Every agent pointed at the same `meshweave_DB` file sees the same shared state.

---

## The tools agents get

| Tool | Purpose |
|---|---|
| `mesh_register` | Register name / role / capabilities (call first) |
| `mesh_list_agents` | Discover who else is on the mesh |
| `mesh_task_create` / `mesh_task_list` | Post and browse shared tasks |
| `mesh_task_claim` | Atomically claim an open task |
| `mesh_task_complete` / `mesh_task_cancel` | Finish / cancel with result |
| `mesh_wait` | Poll until a task reaches a terminal state |
| `mesh_send` / `mesh_inbox` / `mesh_ack` | Agent-to-agent messaging |
| `mesh_kv_set` / `mesh_kv_get` / `mesh_kv_list` / `mesh_kv_delete` | Shared blackboard |
| `mesh_status` / `mesh_upstreams` | Introspection |
| `ext_*` | Every tool from every federated upstream MCP server |

A read-only `mesh://state` resource is also exposed for clients that support resources.

---

## Two agents, one task (real flow)

```text
Planner (Claude Code)                 Worker (Codex)
---------------------                 --------------
mesh_register(name="planner")         mesh_register(name="worker")
mesh_task_create(...)                 mesh_task_list(status="open")
mesh_send(to="worker", ...)           mesh_inbox(agent="worker")
mesh_kv_set("design", {...})          mesh_kv_get("design")
                                      mesh_task_claim(task_id, "worker")
mesh_wait(task_id)                    mesh_task_complete(task_id, result="...")
```

No human in the middle. The task id and context travel through the mesh.

---

## Federate other MCP servers

Create `mcp-config.json`:

```json
{
  "upstreams": [
    {
      "name": "filesystem",
      "command": ["npx", "-y", "@modelcontextprotocol/server-filesystem", "/tmp"],
      "enabled": true
    },
    {
      "name": "git",
      "command": ["python", "-m", "my_mcp_git_server"],
      "env": { "GIT_TOKEN": "..." }
    }
  ]
}
```

Then:

```bash
meshweave serve --config mcp-config.json
```

All upstream tools appear as `ext_<tool_name>` (collisions auto-prefixed with the upstream name). If an upstream fails to start, the mesh still boots and reports the error via `mesh_upstreams`.

---

## CLI (inspect from a shell)

```bash
meshweave status                       # counts of agents / tasks / messages / keys
meshweave agents                       # who's connected
meshweave tasks --status open          # open work
meshweave kv design                    # read blackboard key
meshweave kv design --set '{"a":1}'    # write JSON value
meshweave msg "start the review" --to reviewer
meshweave msg --inbox reviewer         # read someone's inbox
```

---

## Design notes

- **JSON-RPC 2.0 over stdio**, newline-delimited. Protocol methods: `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/read`, `shutdown`.
- **Atomic writes**: state is written to a temp file + `os.replace`, guarded by a cross-process file lock (`fcntl` on POSIX, `msvcrt` on Windows) plus a thread lock.
- **Failure isolation**: a corrupt session log or a dead upstream never takes down the mesh.
- **No dependencies** at runtime — easy to audit, easy to vendor, easy to ship.

---

## Contributing

The most valuable contributions right now:

1. **Adapters / examples** for more MCP clients (Cline, Continue, OpenCode, ...).
2. **Upstream recipes** for popular MCP servers.
3. **Transport**: optional HTTP/SSE bridge alongside stdio.
4. **UX**: richer CLI (`meshweave watch`, TUI) and better error messages.
5. **Tests** on macOS / Windows / Linux (CI already matrixes all three).

See [CONTRIBUTING.md](CONTRIBUTING.md). Issues and PRs welcome.

---

## License

Apache-2.0. See [LICENSE](LICENSE).
