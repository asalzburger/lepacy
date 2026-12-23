"""Allow running ``python3 -m lepacy_display ...``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
