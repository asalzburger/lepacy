"""CLI for converting OPAL GOPAL ZEBRA FZ geometry dumps to canonical LEPacy SQLite."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from lepacy_db.database import LepacyDatabase
from lepacy_db.validate import validate_database

from .converter import convert_opal_to_db
from .geant3_zebra import G3_SHAPE_NAMES, decode_geant3_geometry
from .zebra_fz import load_zebra_fz


def _cmd_inspect(args: argparse.Namespace) -> int:
    stores = load_zebra_fz(args.fz_file)
    geom = decode_geant3_geometry(stores)
    shapes = Counter(G3_SHAPE_NAMES.get(v.ish, f"SH{v.ish}") for v in geom.volumes.values())
    n_pos = sum(len(v.placements) for v in geom.volumes.values())
    n_posp = sum(
        1 for v in geom.volumes.values() for p in v.placements if p.override_params_cm is not None
    )
    n_div = sum(1 for v in geom.volumes.values() if v.division is not None)
    print(f"File: {args.fz_file}")
    print(f"  Materials (JMATE):  {len(geom.materials)}")
    print(f"  Media (JTMED):      {len(geom.media)}")
    print(f"  Rotations (JROTM):  {len(geom.rotations)}")
    print(f"  Volumes (JVOLUM):   {len(geom.volumes)}")
    print(f"  Placements:         {n_pos} ({n_posp} GSPOSP), {n_div} divisions")
    print(f"  Shapes:             {dict(shapes.most_common())}")
    print(f"  Sensitive sets:     {len(geom.sets)} -> {sorted(geom.sets.keys())}")
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    summary = convert_opal_to_db(
        args.fz_file,
        args.output,
        tag=args.tag,
        root_name=args.root,
        v143_fkls_passive=not args.keep_fkls_sensitive,
    )
    print(
        f"Converted OPAL ({summary.tag}) -> {args.output}\n"
        f"  materials={summary.materials}, media={summary.tracking_media}, "
        f"solids={summary.solids}, volumes={summary.logical_volumes} "
        f"({summary.sensitive_volumes} sensitive), placements={summary.placements}, "
        f"fields={summary.magnetic_fields}\n"
        f"  subsystems={summary.subsystems}"
    )
    if args.validate:
        with LepacyDatabase.open(args.output) as db:
            report = validate_database(db)
        if not report.ok:
            print("VALIDATION FAILED:", file=sys.stderr)
            for err in report.errors[:20]:
                print(f"  ERROR: {err}", file=sys.stderr)
            return 1
        print(f"Validation: OK ({len(report.warnings)} warnings)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="gopal2db",
        description="Convert OPAL GOPAL ZEBRA FZ (.fxinit/.fzinit) geometry dumps to LEPacy SQLite.",
    )
    sub = ap.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect a ZEBRA FZ GEANT3 geometry dump.")
    p_ins.add_argument("fz_file", type=Path, help="Path to fullg*.fxinit or fullg*.fzinit")
    p_ins.set_defaults(func=_cmd_inspect)

    p_conv = sub.add_parser("convert", help="Convert a ZEBRA FZ geometry dump into LEPacy SQLite.")
    p_conv.add_argument("fz_file", type=Path, help="Path to fullg*.fxinit or fullg*.fzinit")
    p_conv.add_argument("-o", "--output", type=Path, required=True, help="Output SQLite DB path")
    p_conv.add_argument("--tag", default=None, help="Epoch tag (default: inferred from filename)")
    p_conv.add_argument("--root", default="OPAL", help="Root GEANT3 volume name (default: OPAL)")
    p_conv.add_argument(
        "--keep-fkls-sensitive",
        action="store_true",
        help="Keep FKLS sensitive (pre-V143 behavior); default marks FKLS passive per GOPAG143.",
    )
    p_conv.add_argument("--validate", action="store_true", help="Run lepacy_db validator after write")
    p_conv.set_defaults(func=_cmd_convert)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
