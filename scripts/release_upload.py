"""Create the v1.0.1 GitHub release and upload the 4 self-built exe assets.

Reads the GitHub token from `git credential fill`. Safe to re-run: reuses an
existing release for the tag and skips assets already uploaded.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = "kardsgaowan/MeshWeave"
TAG = "v1.0.2"
API = "https://api.github.com"
DIST = Path(__file__).resolve().parent.parent / "dist"
ASSETS = ["meshweave.exe"]
NOTES = """## MeshWeave v1.0.2 — 让各个 Agent 互相协同

自研版本，项目由 AGENT-HUD 更名为 MeshWeave，采用独立架构与实现：零依赖 MCP 联邦网关 + 多 Agent 协作总线。

自研 1.0.1 版本：完整的桌面 HUD + MCP 联邦网关，多 Agent 通过 MCP 端点协同工作。

### 包含的可执行文件
- `MeshWeave.exe` — 桌面主程序：实时显示各 Agent 的任务、消息、黑板状态
- `meshweave-engine.exe` — 协作引擎
- `meshweave-mcp.exe` — MCP 服务运行时
- `uninstall.exe` — 卸载器

### 核心能力
- 共享任务队列（建任务 / 原子认领 / 完成回执）
- Agent 间消息（点对点 + 广播）、共享黑板、Agent 注册表
- MCP 联邦：外部 MCP server 工具自动发现，以 `ext_*` 暴露给所有 Agent
- 零 Python 依赖即可运行打包版

### 验证
- ruff clean，12 个测试通过；CI 覆盖 3 系统 × 2 Python 版本
- 端到端验证：双 Agent 协作流程 + 上游 MCP 联邦
"""


def get_token() -> str:
    out = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise RuntimeError("no token in git credential fill")


def req(url: str, token: str, method: str = "GET", body: bytes | None = None,
        content_type: str = "application/json") -> tuple[int, object]:
    headers = {
        "User-Agent": "meshweave-release",
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": content_type,
    }
    r = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(r, timeout=120) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def main() -> int:
    token = get_token()

    # 1. find or create the release
    code, data = req(f"{API}/repos/{REPO}/releases/tags/{TAG}", token)
    if code == 200:
        release_id = data["id"]
        print(f"reuse release {release_id}: {data['html_url']}")
    elif code == 404:
        payload = json.dumps({
            "tag_name": TAG,
            "name": "v1.0.1 - 让各个 Agent 互相协同（自研桌面版）",
            "body": NOTES,
            "draft": False,
            "prerelease": False,
        }).encode("utf-8")
        code, data = req(f"{API}/repos/{REPO}/releases", token, "POST", payload)
        if code != 201:
            print(f"create release FAILED {code}: {str(data)[:500]}")
            return 1
        release_id = data["id"]
        print(f"created release {release_id}: {data['html_url']}")
    else:
        print(f"lookup release FAILED {code}: {str(data)[:300]}")
        return 1

    # 2. list existing assets
    code, assets = req(f"{API}/repos/{REPO}/releases/{release_id}/assets", token)
    existing = {a["name"] for a in assets} if code == 200 else set()

    # 3. upload each exe as raw bytes (GitHub recommended flow)
    for name in ASSETS:
        path = DIST / name
        if not path.exists():
            print(f"MISSING asset file: {path}")
            return 1
        if name in existing:
            print(f"skip existing asset: {name}")
            continue
        upload_url = f"https://uploads.github.com/repos/{REPO}/releases/{release_id}/assets?name={urllib.parse.quote(name)}"
        content = path.read_bytes()
        code, data = req(upload_url, token, "POST", content,
                         content_type="application/octet-stream")
        if code == 201:
            print(f"uploaded: {name} -> {data.get('browser_download_url')} ({len(content)/1048576:.1f} MB)")
        else:
            print(f"upload FAILED {name}: {code} {str(data)[:300]}")
            return 1

    print("DONE: all v1.0.1 assets uploaded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
