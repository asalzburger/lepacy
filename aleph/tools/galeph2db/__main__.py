"""Allow running ``python3 -m galeph2db ...``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
