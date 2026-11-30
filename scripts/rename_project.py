"""One-shot rename: MeshWeave -> MeshWeave across the whole project.

Run from the repo root. Skips .git / dist / build / caches.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "dist", "build", "__pycache__", ".pytest_cache", ".ruff_cache"}
TEXT_EXT = {".py", ".md", ".toml", ".yml", ".yaml", ".json", ".bat", ".spec", ".txt", ""}

# Longest first so nothing gets partially eaten.
REPLACEMENTS = [
    ("MESHWEAVE_DB", "MESHWEAVE_DB"),
    ("MeshWeave.exe", "MeshWeave.exe"),
    ("MeshWeave", "MeshWeave"),
    ("MeshWeave", "MeshWeave"),
    ("meshweave", "meshweave"),
    ("meshweave", "meshweave"),
]

# File/dir renames (applied after text rewrite).
RENAMES = [
    ("meshweave", "meshweave"),
    ("meshweave.spec", "meshweave.spec"),
    ("meshweave_entry.py", "meshweave_entry.py"),
]


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix in TEXT_EXT or p.name in {"meshweave.spec", "LICENSE", ".gitignore"}:
                yield p


def main() -> None:
    for path in iter_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        new = text
        for old, repl in REPLACEMENTS:
            new = new.replace(old, repl)
        if new != text:
            path.write_text(new, encoding="utf-8")
            print(f"text: {path.relative_to(ROOT)}")

    for old, new in RENAMES:
        src = ROOT / old
        dst = ROOT / new
        if src.exists() and not dst.exists():
            src.rename(dst)
            print(f"rename: {old} -> {new}")

    # Reset the GitHub clone URL that the rewrite produced (repo rename is done separately).
    contributing = ROOT / "CONTRIBUTING.md"
    if contributing.exists():
        t = contributing.read_text(encoding="utf-8")
        t = re.sub(
            r"github\.com/kardsgaowan/MeshWeave\.git",
            "github.com/kardsgaowan/MeshWeave.git",
            t,
        )
        contributing.write_text(t, encoding="utf-8")

    print("DONE: MeshWeave -> MeshWeave")


if __name__ == "__main__":
    main()
