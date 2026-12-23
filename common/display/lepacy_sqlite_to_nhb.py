#!/usr/bin/env python3
"""Standalone CLI shim: convert a LEPacy SQLite DB into a Nodehammer .nhb.zst or .json.

Equivalent to ``python3 -m lepacy_display convert ...``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_COMMON_PY = Path(__file__).resolve().parents[1] / "python"
if str(_COMMON_PY) not in sys.path:
    sys.path.insert(0, str(_COMMON_PY))

from lepacy_display import convert_sqlite_to_nhb  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sqlite_db", type=Path, help="Input LEPacy SQLite database")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output .nhb.zst or .json")
    parser.add_argument("--nodehammer", type=Path, default=None, help="Path to nodehammer executable")
    args = parser.parse_args()

    n_nodes = convert_sqlite_to_nhb(args.sqlite_db, args.output, nodehammer=args.nodehammer)
    print(f"Wrote {args.output} ({n_nodes} nodes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
