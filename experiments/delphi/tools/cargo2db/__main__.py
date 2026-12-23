"""Module entrypoint for `python3 -m cargo2db`."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
