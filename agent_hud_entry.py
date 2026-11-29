"""Executable entry point for AGENT-HUD.

- Double-click / no args  -> desktop HUD window (live collaboration dashboard)
- With CLI args           -> CLI (serve / status / tasks / kv / msg / --version)
"""
import sys

from agent_hud.cli import main as cli_main


def main() -> None:
    if len(sys.argv) > 1:
        cli_main()
        return
    # No args: launch the live HUD window.
    from agent_hud.hud import main as hud_main

    hud_main()


if __name__ == "__main__":
    main()
