"""Command-line interface for LEPacy Nodehammer 3D detector displays."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .converter import (
    EXPERIMENTS,
    convert_sqlite_to_nhb,
    find_style_config,
    pack_nhproj,
)


def _cmd_convert(args: argparse.Namespace) -> int:
    n_nodes = convert_sqlite_to_nhb(
        args.sqlite_db,
        args.output,
        nodehammer=args.nodehammer,
    )
    print(f"Wrote {args.output} ({n_nodes} nodes)")
    return 0


def _cmd_pack(args: argparse.Namespace) -> int:
    out = pack_nhproj(
        args.sqlite_db,
        args.output,
        style_config=args.config,
        nodehammer=args.nodehammer,
    )
    print(f"Packed {out}")
    return 0


def _cmd_style(args: argparse.Namespace) -> int:
    print(find_style_config(args.experiment, args.name))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lepacy-display",
        description="Convert LEPacy SQLite geometries into Nodehammer scenes (.nhb.zst) and styled projects (.nhproj).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_conv = sub.add_parser(
        "convert",
        help="Convert a LEPacy SQLite database into a Nodehammer .nhb.zst (or semantic .json)",
    )
    p_conv.add_argument("sqlite_db", type=Path, help="Input LEPacy SQLite database")
    p_conv.add_argument("-o", "--output", type=Path, required=True, help="Output .nhb.zst or .json path")
    p_conv.add_argument("--nodehammer", type=Path, default=None, help="Explicit path to nodehammer executable")
    p_conv.set_defaults(func=_cmd_convert)

    p_pack = sub.add_parser(
        "pack",
        help="Convert a LEPacy SQLite DB and pack a styled .nhproj archive using the experiment's Nodehammer style",
    )
    p_pack.add_argument("sqlite_db", type=Path, help="Input LEPacy SQLite database")
    p_pack.add_argument("-o", "--output", type=Path, required=True, help="Output .nhproj archive path")
    p_pack.add_argument(
        "-c",
        "--config",
        type=Path,
        default=None,
        help="Nodehammer TOML style config (auto-detected from experiments/<exp>/display/<exp>.toml if omitted)",
    )
    p_pack.add_argument("--nodehammer", type=Path, default=None, help="Explicit path to nodehammer executable")
    p_pack.set_defaults(func=_cmd_pack)

    p_style = sub.add_parser(
        "style",
        help="Print the resolved Nodehammer style TOML path for a LEP experiment",
    )
    p_style.add_argument("experiment", choices=EXPERIMENTS, help="LEP experiment name")
    p_style.add_argument("--name", default=None, help="Optional alternate style filename inside display/")
    p_style.set_defaults(func=_cmd_style)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
