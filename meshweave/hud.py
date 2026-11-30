"""Desktop HUD window: live view of the shared agent collaboration state.

Double-click `meshweave.exe` (no args) -> this window opens and refreshes every
2 seconds. It reads the same MESHWEAVE_DB the MCP server writes.
"""
from __future__ import annotations

import json
import os
import tkinter as tk
from pathlib import Path

from .store import MeshStore


def _db_path() -> Path:
    return Path(os.environ.get("MESHWEAVE_DB", Path.home() / ".meshweave" / "mesh.json"))


def main() -> None:  # pragma: no cover - GUI
    root = tk.Tk()
    root.title("MeshWeave - 多 Agent 协同面板")
    root.geometry("900x620")
    root.configure(bg="#0d1117")

    header = tk.Label(
        root,
        text="MeshWeave  ·  让各个 Agent 互相协同",
        fg="#58a6ff",
        bg="#0d1117",
        font=("Consolas", 15, "bold"),
        anchor="w",
    )
    header.pack(fill="x", padx=16, pady=(14, 4))

    meta = tk.Label(root, fg="#8b949e", bg="#0d1117", font=("Consolas", 10), anchor="w")
    meta.pack(fill="x", padx=16)

    text = tk.Text(
        root,
        bg="#010409",
        fg="#c9d1d9",
        insertbackground="#c9d1d9",
        font=("Consolas", 11),
        wrap="word",
        relief="flat",
        padx=14,
        pady=10,
    )
    text.pack(fill="both", expand=True, padx=12, pady=10)

    status = tk.Label(root, fg="#3fb950", bg="#0d1117", font=("Consolas", 10), anchor="w")
    status.pack(fill="x", padx=16, pady=(0, 10))

    store = MeshStore(_db_path())

    def refresh() -> None:
        try:
            root.after(2000, refresh)
            agents = store.list_agents()
            tasks = store.list_tasks()
            messages = store.feed(limit=8)
            board = store.kv_list()

            meta.config(text=f"db: {store.path}    agents: {len(agents)}    tasks: {len(tasks)}    keys: {len(board)}")

            text.delete("1.0", "end")
            text.insert("end", "== AGENTS ==\n", "h")
            if agents:
                for a in agents:
                    caps = ", ".join(a.get("capabilities", [])) or "-"
                    text.insert("end", f"  {a['name']:<18} {a.get('role',''):<14} [{caps}]\n")
            else:
                text.insert("end", "  (none yet - agents call mesh_register)\n")

            text.insert("end", "\n== TASKS ==\n", "h")
            if tasks:
                for t in tasks[-12:]:
                    line = f"  [{t['status']:<8}] {t['id']}  {t['title']}  <- {t.get('claimed_by') or '-'}\n"
                    text.insert("end", line, t["status"])
                    if t.get("result"):
                        text.insert("end", f"      result: {t['result'][:80]}\n")
            else:
                text.insert("end", "  (no tasks yet)\n")

            text.insert("end", "\n== BROADCAST MESSAGES ==\n", "h")
            if messages:
                for m in messages:
                    text.insert("end", f"  {m['sender']} -> {m['recipient']}: {m['body'][:90]}\n")
            else:
                text.insert("end", "  (no broadcast messages)\n")

            text.insert("end", "\n== BLACKBOARD ==\n", "h")
            if board:
                for k, v in board.items():
                    text.insert("end", f"  {k} = {json.dumps(v.get('value'), ensure_ascii=False)[:90]}\n")
            else:
                text.insert("end", "  (empty)\n")

            text.tag_config("h", foreground="#58a6ff", font=("Consolas", 11, "bold"))
            text.tag_config("done", foreground="#3fb950")
            text.tag_config("claimed", foreground="#d29922")
            text.tag_config("failed", foreground="#f85149")
            text.config(state="disabled")
            text.config(state="normal")
            status.config(text=f"● live  ·  refresh 2s  ·  {Path(__file__).name}")
        except Exception as exc:  # noqa: BLE001 - never let the GUI die on bad state
            status.config(text=f"! read error: {exc}", fg="#f85149")

    refresh()
    root.mainloop()
