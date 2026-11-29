"""CLI: run the MCP server, or inspect the mesh from the shell."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .server import build_server
from .store import MeshStore
from .upstream import UpstreamRegistry, load_config


def default_db() -> Path:
    import os

    return Path(os.environ.get("agent_hud_DB", Path.home() / ".agent-hud" / "mesh.json"))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agent-hud",
        description="Federate MCP servers and let multiple coding agents collaborate on shared tasks.",
    )
    p.add_argument("--version", action="version", version=f"agent-hud {__version__}")
    p.add_argument("--db", type=Path, help=f"state file (default: {default_db()})")
    p.add_argument("--config", type=Path, help="upstream MCP servers JSON config")
    sub = p.add_subparsers(dest="command")

    sub.add_parser("serve", help="run the stdio MCP server (for MCP clients)")
    sub.add_parser("status", help="show mesh status")
    sub.add_parser("agents", help="list registered agents")

    tasks = sub.add_parser("tasks", help="list tasks")
    tasks.add_argument("--status", help="filter by status")
    tasks.add_argument("--claimed-by", help="filter by agent")
    tasks.add_argument("--json", action="store_true")

    board = sub.add_parser("kv", help="inspect the blackboard")
    board.add_argument("key", nargs="?", help="key to read; omit to list all")
    board.add_argument("--set", metavar="VALUE", help="write VALUE to key")
    board.add_argument("--author", default="cli")

    msg = sub.add_parser("msg", help="send / read messages")
    msg.add_argument("body", nargs="?", help="message body to send")
    msg.add_argument("--from", dest="sender", default="cli")
    msg.add_argument("--to", dest="recipient", default="*")
    msg.add_argument("--inbox", metavar="AGENT", help="read inbox for AGENT")

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    db = args.db or default_db()
    store = MeshStore(db)

    if args.command == "serve":
        upstream = UpstreamRegistry(load_config(args.config))
        server = build_server(store, upstream)
        server.run_stdio()
        return 0

    if args.command in (None, "status"):
        data = store.snapshot()
        data["upstreams"] = [
            {"name": c.name, "command": c.command}
            for c in load_config(args.config)
        ]
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    if args.command == "agents":
        print(json.dumps(store.list_agents(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "tasks":
        tasks = store.list_tasks(args.status, args.claimed_by)
        if args.json:
            print(json.dumps(tasks, ensure_ascii=False, indent=2))
        else:
            for t in tasks:
                print(f"[{t['status']:<9}] {t['id']}  {t['title']}  ({t['claimed_by'] or '-'})")
        return 0

    if args.command == "kv":
        if args.key and args.set is not None:
            value: object = args.set
            try:
                value = json.loads(args.set)
            except json.JSONDecodeError:
                pass
            print(json.dumps(store.kv_set(args.key, value, args.author), ensure_ascii=False, indent=2))
        elif args.key:
            print(json.dumps(store.kv_get(args.key), ensure_ascii=False, indent=2))
        else:
            print(json.dumps(store.kv_list(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "msg":
        if args.inbox:
            msgs = store.inbox(args.inbox)
            print(json.dumps(msgs, ensure_ascii=False, indent=2))
        elif args.body:
            print(
                json.dumps(
                    store.send_message(args.sender, args.recipient, args.body),
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print(json.dumps(store.inbox("cli"), ensure_ascii=False, indent=2))
        return 0

    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
