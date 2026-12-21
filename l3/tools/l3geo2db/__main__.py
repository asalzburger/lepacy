"""Allow ``python3 -m l3geo2db`` invocation."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
