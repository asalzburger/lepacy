"""Command-line interface for ``l3geo2db`` (EOS DBL3/RZ inspector & SQLite builder)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .converter import build_l3_db
from .dbl3_rz import RZFile, extract_l3_dbl3


def _cmd_inspect(args: argparse.Namespace) -> int:
    target = Path(args.path)
    if target.is_dir():
        params = extract_l3_dbl3(target)
        print(json.dumps(params.to_metadata_dict(), indent=2))
        return 0

    with RZFile(target) as rz:
        dirs = rz.walk()
        print(f"RZ file: {target} (LREC={rz.lrec}, {len(dirs)} directories)")
        if args.dir:
            d = rz.cd(args.dir)
            print(f"Directory {args.dir}: nsd={d.nsd}, nkeys={d.nkeys}, nwkey={d.nwkey}")
            if d.subdirs:
                print(f"  subdirs: {sorted(d.subdirs)}")
            for ki in range(min(d.nkeys, args.max_keys)):
                bank = rz.read_bank(d, ki)
                flts = [round(v, 4) for v in bank.as_floats()[:12]]
                print(f"  key[{ki}] bank={bank.bank_id} nd={bank.nd} nw={bank.nwords} floats[:12]={flts}")
        else:
            for dpath, d in dirs[: args.limit]:
                print(f"  {dpath:48s} nsd={d.nsd:2d} nkeys={d.nkeys:4d}")
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    dbl3_dir = None if args.mode == "parametric" else args.dbl3_dir
    if args.mode == "dbl3" and not dbl3_dir:
        raise SystemExit("--mode dbl3 requires --dbl3-dir <path/to/eos/db/year>")

    summary = build_l3_db(
        args.output,
        epoch=args.epoch,
        dbl3_dir=dbl3_dir,
        tag=args.tag,
        validate=args.validate,
        overwrite=not args.no_overwrite,
    )
    print(f"Built L3 SQLite DB: {summary.output_path}")
    print(f"  epoch_tag         : {summary.epoch_tag}")
    print(f"  source_mode       : {summary.source_mode}")
    if summary.dbl3_dir:
        print(f"  dbl3_dir          : {summary.dbl3_dir}")
        print(f"  banks_loaded      : {len(summary.banks_loaded)} ({', '.join(summary.banks_loaded)})")
    print(f"  subsystems        : {', '.join(summary.subsystems)}")
    print(f"  solids / lvols    : {summary.n_solids} / {summary.n_logical_volumes}")
    print(f"  placements        : {summary.n_placements}")
    print(f"  sensitive lvols   : {summary.n_sensitive_volumes}")
    print(f"  alignments        : {summary.n_alignments}")
    if args.validate:
        print(f"  validation        : {summary.n_validation_errors} errors, {summary.n_validation_warnings} warnings")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="l3geo2db",
        description="L3 CERN EOS DBL3/ZEBRA RZ inspector and LEPacy SQLite geometry builder",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect an EOS DBL3 directory or single ZEBRA RZ file")
    p_ins.add_argument("path", help="Path to an EOS DBL3 year directory (e.g. .../db/99) or single RZ file")
    p_ins.add_argument("--dir", help="Specific RZ directory path to dump (e.g. /DBHC/HCBAR/HCBGEOM/RINGGEOM)")
    p_ins.add_argument("--max-keys", type=int, default=6, help="Max keys to sample when --dir is given")
    p_ins.add_argument("--limit", type=int, default=80, help="Max directories to list when walking a file")
    p_ins.set_defaults(func=_cmd_inspect)

    p_bld = sub.add_parser("build", help="Build a canonical LEPacy SQLite geometry database for L3")
    p_bld.add_argument("-o", "--output", required=True, help="Output SQLite database path")
    p_bld.add_argument(
        "--mode",
        choices=("auto", "dbl3", "parametric"),
        default="auto",
        help="Build mode: 'dbl3' reads EOS DBL3/RZ, 'parametric' runs offline, 'auto' uses --dbl3-dir if supplied",
    )
    p_bld.add_argument("--dbl3-dir", help="Path to CERN EOS L3 DBL3 year directory (e.g. .../castor2015/db/99)")
    p_bld.add_argument(
        "--epoch",
        default="auto",
        help="Detector epoch ('auto', 'lep2', 'lep1', '1999', '1994', '1991')",
    )
    p_bld.add_argument("--tag", help="Override SQLite epoch tag (default derived from epoch/year)")
    p_bld.add_argument("--validate", action="store_true", help="Run lepacy_db schema & consistency validation")
    p_bld.add_argument("--no-overwrite", action="store_true", help="Fail if output SQLite file already exists")
    p_bld.set_defaults(func=_cmd_build)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
