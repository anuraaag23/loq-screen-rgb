"""Windowless launcher for Windows Startup and tray-only double-click."""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = str(Path(__file__).resolve().parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from loq_screen_rgb.app import main  # noqa: E402

if __name__ == "__main__":
    argv = sys.argv[1:] if len(sys.argv) > 1 else ["--tray"]
    raise SystemExit(main(argv))
