"""Allow running with ``python -m loq_screen_rgb``."""

from .app import main

if __name__ == "__main__":
    raise SystemExit(main())
