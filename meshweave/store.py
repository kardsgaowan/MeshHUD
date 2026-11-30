"""Shared state persisted to a single JSON file with a process-wide file lock.

All agents talking to the same mesh instance see the same tasks / messages /
blackboard / registry. Writes are atomic (temp file + os.replace) and guarded
by a cross-process lock so concurrent MCP clients cannot corrupt state.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl  # type: ignore[import-not-found]  # POSIX
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt  # type: ignore[import-not-found]  # Windows
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None  # type: ignore[assignment]


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


@dataclass
class Task:
    id: str
    title: str
    description: str = ""
    status: str = "open"  # open | claimed | done | failed
    created_by: str = ""
    claimed_by: str = ""
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    result: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Message:
    id: str
    sender: str
    recipient: str  # "*" for broadcast
    body: str
    created_at: str = field(default_factory=_now)
    read_by: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentInfo:
    name: str
    role: str = ""
    capabilities: list[str] = field(default_factory=list)
    last_seen: str = field(default_factory=_now)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class MeshStore:
    """Thread-safe, process-safe JSON-backed store for collaboration state."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._thread_lock = threading.RLock()
        self._lock_file: Any = None
        self._ensure()

    # ---------- persistence ----------

    def _ensure(self) -> None:
        if not self.path.exists():
            self._write(
                {
                    "version": 1,
                    "tasks": {},
                    "messages": [],
                    "blackboard": {},
                    "agents": {},
                    "activity": [],
                }
            )

    def _read(self) -> dict[str, Any]:
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, json.JSONDecodeError):
            return {
                "version": 1,
                "tasks": {},
                "messages": [],
                "blackboard": {},
                "agents": {},
                "activity": [],
            }

    def _write(self, data: dict[str, Any]) -> None:
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), prefix=".mesh-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    @contextmanager
    def transaction(self) -> Iterator[dict[str, Any]]:
        """Read-modify-write under lock. Yields the live state dict."""
        with self._thread_lock, self._file_lock():
            data = self._read()
            yield data
            self._write(data)

    @contextmanager
    def _file_lock(self) -> Iterator[None]:
        lock_path = self.path.with_suffix(self.path.suffix + ".lock")
        self._lock_file = lock_path.open("a+")
        try:
            if fcntl is not None:
                fcntl.flock(self._lock_file.fileno(), fcntl.LOCK_EX)
            elif msvcrt is not None:
                self._lock_file.seek(0)
                msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_LOCK, 1)
            yield
        finally:
            try:
                if fcntl is not None:
                    fcntl.flock(self._lock_file.fileno(), fcntl.LOCK_UN)
                elif msvcrt is not None:
                    self._lock_file.seek(0)
                    msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            finally:
                self._lock_file.close()
                self._lock_file = None

    @staticmethod
    def _log(data: dict[str, Any], action: str, **fields: Any) -> None:
        data.setdefault("activity", []).append({"at": _now(), "action": action, **fields})
        data["activity"] = data["activity"][-200:]

    # ---------- agents ----------

    def register_agent(self, name: str, role: str = "", capabilities: list[str] | None = None) -> dict[str, Any]:
        with self.transaction() as data:
            agent = AgentInfo(name=name, role=role, capabilities=capabilities or [])
            data.setdefault("agents", {})[name] = agent.as_dict()
            self._log(data, "agent_register", agent=name)
            return agent.as_dict()

    def list_agents(self) -> list[dict[str, Any]]:
        with self.transaction() as data:
            return list(data.get("agents", {}).values())

    def heartbeat(self, name: str, role: str = "", capabilities: list[str] | None = None) -> dict[str, Any]:
        with self.transaction() as data:
            agents = data.setdefault("agents", {})
            existing = agents.get(name, {})
            agent = AgentInfo(
                name=name,
                role=role or existing.get("role", ""),
                capabilities=capabilities or existing.get("capabilities", []),
            )
            agents[name] = agent.as_dict()
            return agent.as_dict()

    # ---------- tasks ----------

    def create_task(
        self,
        title: str,
        description: str = "",
        created_by: str = "",
        assign_to: str = "",
    ) -> dict[str, Any]:
        with self.transaction() as data:
            task = Task(
                id=_new_id("task"),
                title=title,
                description=description,
                created_by=created_by,
                status="claimed" if assign_to else "open",
                claimed_by=assign_to,
            )
            data.setdefault("tasks", {})[task.id] = task.as_dict()
            self._log(data, "task_create", task_id=task.id, by=created_by)
            return task.as_dict()

    def list_tasks(self, status: str | None = None, claimed_by: str | None = None) -> list[dict[str, Any]]:
        with self.transaction() as data:
            tasks = list(data.get("tasks", {}).values())
            if status:
                tasks = [t for t in tasks if t["status"] == status]
            if claimed_by:
                tasks = [t for t in tasks if t["claimed_by"] == claimed_by]
            return sorted(tasks, key=lambda t: t["created_at"])

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        with self.transaction() as data:
            return data.get("tasks", {}).get(task_id)

    def claim_task(self, task_id: str, agent: str) -> dict[str, Any]:
        with self.transaction() as data:
            task = data.get("tasks", {}).get(task_id)
            if not task:
                raise KeyError(task_id)
            if task["status"] != "open":
                raise ValueError(f"task {task_id} is {task['status']}, not open")
            task["status"] = "claimed"
            task["claimed_by"] = agent
            task["updated_at"] = _now()
            self._log(data, "task_claim", task_id=task_id, agent=agent)
            return task

    def complete_task(self, task_id: str, agent: str, result: str = "", failed: bool = False) -> dict[str, Any]:
        with self.transaction() as data:
            task = data.get("tasks", {}).get(task_id)
            if not task:
                raise KeyError(task_id)
            task["status"] = "failed" if failed else "done"
            task["result"] = result
            task["updated_at"] = _now()
            self._log(data, "task_complete", task_id=task_id, agent=agent, status=task["status"])
            return task

    def cancel_task(self, task_id: str) -> dict[str, Any]:
        with self.transaction() as data:
            task = data.get("tasks", {}).get(task_id)
            if not task:
                raise KeyError(task_id)
            task["status"] = "cancelled"
            task["updated_at"] = _now()
            self._log(data, "task_cancel", task_id=task_id)
            return task

    # ---------- messages ----------

    def send_message(self, sender: str, recipient: str, body: str) -> dict[str, Any]:
        with self.transaction() as data:
            msg = Message(id=_new_id("msg"), sender=sender, recipient=recipient, body=body)
            data.setdefault("messages", []).append(msg.as_dict())
            self._log(data, "message_send", msg_id=msg.id, sender=sender, recipient=recipient)
            return msg.as_dict()

    def inbox(self, agent: str, unread_only: bool = False, limit: int = 50) -> list[dict[str, Any]]:
        with self.transaction() as data:
            messages = data.get("messages", [])
            visible = [
                m for m in messages
                if m["recipient"] in {"*", agent}
                and (not unread_only or agent not in m.get("read_by", []))
            ]
            return visible[-limit:]

    def feed(self, limit: int = 20) -> list[dict[str, Any]]:
        """Recent messages across all recipients, for the HUD activity feed."""
        with self.transaction() as data:
            return list(data.get("messages", []))[-limit:]

    def ack_messages(self, agent: str, message_ids: list[str] | None = None) -> int:
        with self.transaction() as data:
            count = 0
            for m in data.get("messages", []):
                if m["recipient"] not in {"*", agent}:
                    continue
                if message_ids and m["id"] not in message_ids:
                    continue
                if agent not in m.get("read_by", []):
                    m.setdefault("read_by", []).append(agent)
                    count += 1
            return count

    # ---------- blackboard ----------

    def kv_set(self, key: str, value: Any, author: str = "") -> dict[str, Any]:
        with self.transaction() as data:
            entry = {"key": key, "value": value, "author": author, "updated_at": _now()}
            data.setdefault("blackboard", {})[key] = entry
            self._log(data, "kv_set", key=key, author=author)
            return entry

    def kv_get(self, key: str) -> Any:
        with self.transaction() as data:
            entry = data.get("blackboard", {}).get(key)
            return entry.get("value") if entry else None

    def kv_list(self, prefix: str = "") -> dict[str, Any]:
        with self.transaction() as data:
            board = data.get("blackboard", {})
            return {k: v for k, v in board.items() if k.startswith(prefix)}

    def kv_delete(self, key: str) -> bool:
        with self.transaction() as data:
            return data.setdefault("blackboard", {}).pop(key, None) is not None

    def snapshot(self) -> dict[str, Any]:
        with self.transaction() as data:
            return {
                "tasks": len(data.get("tasks", {})),
                "messages": len(data.get("messages", [])),
                "agents": len(data.get("agents", {})),
                "blackboard_keys": len(data.get("blackboard", {})),
                "path": str(self.path),
            }
