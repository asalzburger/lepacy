"""Module entrypoint for ``python3 -m gopal2db``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
