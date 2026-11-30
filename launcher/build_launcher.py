"""Build MeshHUD.exe — a clean launcher that boots Agent HUD with 4 features disabled.

Disabled features: 更新(update) / 订阅(subscription) / 局域网(LAN) / 远程(remote).
Method: write the app's own runtime switches to OFF in its data dir before launch,
set the no-auto-update env var, then start the original HUD exe in the same dir.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APPDATA = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
# The renamed launcher still drives the original HUD binary, so the switches
# must land in the directory that binary actually reads.
DATA_DIR = APPDATA / "Agent HUD"
SETTINGS = DATA_DIR / "settings.json"
# Also seed the renamed dir so a renamed build of the HUD picks them up.
RENAMED_DIR = APPDATA / "MeshHUD"

# The four feature switches forced OFF every launch.
FORCED_FLAGS = {
    "local-network.enabled.v1": False,   # 局域网
    "remote.sessions.enabled": False,    # 远程会话
    "remote.conversations": False,       # 远程对话
    "subscription.enabled": False,       # 订阅
    "subscription.active": False,
    "autoUpdate": False,                  # 更新
    "updater.enabled": False,
}

ORIGINAL_EXE = "Agent HUD.exe"


def ensure_settings() -> dict:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    import json

    data: dict = {}
    if SETTINGS.exists():
        try:
            data = json.loads(SETTINGS.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
    data.update(FORCED_FLAGS)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    SETTINGS.write_text(payload, encoding="utf-8")
    RENAMED_DIR.mkdir(parents=True, exist_ok=True)
    (RENAMED_DIR / "settings.json").write_text(payload, encoding="utf-8")
    return data


def launch() -> None:
    ensure_settings()
    # Hard-disable the updater at process level too.
    os.environ["AGY_CLI_DISABLE_AUTO_UPDATE"] = "1"
    os.environ["MESH_HUD_NO_UPDATE"] = "1"

    exe_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    # When frozen, the sibling original exe sits next to MeshHUD.exe.
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    target = base / ORIGINAL_EXE
    if not target.exists():
        # Fallback: look in the given default HUD install dir.
        target = Path(r"C:\Users\liuxiaoqiang\AppData\Local\Agent HUD") / ORIGINAL_EXE
    if not target.exists():
        print(f"[MeshHUD] original HUD not found: {target}")
        sys.exit(2)
    print(f"[MeshHUD] features disabled: update/subscription/LAN/remote")
    print(f"[MeshHUD] settings: {SETTINGS}")
    print(f"[MeshHUD] launching: {target}")
    os.startfile(str(target))  # noqa: S606 - Windows shell launch of sibling app


if __name__ == "__main__":
    launch()
