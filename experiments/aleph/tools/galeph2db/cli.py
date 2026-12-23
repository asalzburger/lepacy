"""Command-line interface for converting ALEPH ADBSCONS (BOS DAF) to LEPacy SQLite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from lepacy_db.database import LepacyDatabase
from lepacy_db.validate import validate_database

from .bos_daf import BosDafFile
from .converter import DEFAULT_SUBSYSTEMS, convert_aleph_to_db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="galeph2db",
        description="Convert ALEPH ADBSCONS BOS DAF + GALEPH geometry into canonical LEPacy SQLite.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ep = sub.add_parser("list-epochs", help="List all ADBR epochs in an ADBSCONS .daf file.")
    p_ep.add_argument("daf", type=Path, help="Path to adbs314.daf")

    p_cv = sub.add_parser("convert", help="Convert ALEPH geometry for a chosen period/run into SQLite.")
    p_cv.add_argument("daf", type=Path, help="Path to adbs314.daf")
    p_cv.add_argument("-o", "--output", type=Path, required=True, help="Output SQLite database path")
    p_cv.add_argument("--period", type=int, default=None, help="ADBR period (e.g. 200000 for LEP2, 199400 for LEP1)")
    p_cv.add_argument("--run", type=int, default=None, help="Select epoch by run number (overrides --period)")
    p_cv.add_argument("--tag", type=str, default=None, help="Epoch tag in SQLite (default: aleph_<period>)")
    p_cv.add_argument(
        "--subsystems",
        type=str,
        default=None,
        help=f"Comma-separated subsystems to build (default: {','.join(DEFAULT_SUBSYSTEMS)})",
    )
    p_cv.add_argument("--field", type=float, default=1.5, help="Solenoid Bz in Tesla (default: 1.5)")
    p_cv.add_argument("--validate", action="store_true", help="Run lepacy_db validator after writing")
    p_cv.add_argument("--json", action="store_true", help="Emit JSON summary to stdout")

    args = parser.parse_args(argv)

    if args.cmd == "list-epochs":
        daf = BosDafFile(args.daf)
        print(f"Loaded {args.daf} ({daf.total_banks} banks, {daf.unique_bank_names} unique names)")
        print("Period | FirstRun | BP VD IT TP EC LC SA HC MU TR GE DB SI BC")
        for ep in daf.get_adbr_epochs():
            codes = " ".join(f"{ep.setup(k):2d}" for k in ("BP", "VD", "IT", "TP", "EC", "LC", "SA", "HC", "MU", "TR", "GE", "DB", "SI", "BC"))
            print(f"{ep.period:6d} | {ep.first_run:8d} | {codes}")
        return 0

    if args.cmd == "convert":
        subs = [s.strip() for s in args.subsystems.split(",") if s.strip()] if args.subsystems else None
        stats = convert_aleph_to_db(
            args.daf,
            args.output,
            period=args.period,
            run=args.run,
            tag=args.tag,
            subsystems=subs,
            field_tesla=args.field,
        )

        val_ok: bool | None = None
        val_errors: list[str] = []
        val_warnings: list[str] = []
        if args.validate:
            with LepacyDatabase.open(args.output, read_only=True) as db:
                rep = validate_database(db)
                val_ok = rep.ok
                val_errors = list(rep.errors)
                val_warnings = list(rep.warnings)

        if args.json:
            payload = {
                "output": str(args.output),
                "period": stats.period,
                "first_run": stats.first_run,
                "subsystems": stats.subsystems_built,
                "vdet_faces_placed": stats.vdet_faces_placed,
                "scal_layers_placed": stats.scal_layers_placed,
                "materials": stats.materials,
                "tracking_media": stats.tracking_media,
                "solids": stats.solids,
                "logical_volumes": stats.logical_volumes,
                "placements": stats.placements,
                "sensitive_volumes": stats.sensitive_volumes,
                "magnetic_fields": stats.magnetic_fields,
                "validation_ok": val_ok,
                "validation_errors": val_errors,
                "validation_warnings": val_warnings,
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(
                f"Wrote ALEPH period {stats.period} (run >= {stats.first_run}) to {args.output}\n"
                f"  subsystems={','.join(stats.subsystems_built)} "
                f"(vdet_faces={stats.vdet_faces_placed}, scal_layers={stats.scal_layers_placed})\n"
                f"  materials={stats.materials}, tracking_media={stats.tracking_media}, "
                f"solids={stats.solids}, logical_volumes={stats.logical_volumes}, "
                f"placements={stats.placements}, sensitive_volumes={stats.sensitive_volumes}, "
                f"fields={stats.magnetic_fields}"
            )
            if val_ok is not None:
                print(f"  validation: {'OK' if val_ok else 'FAILED'}")
                for e in val_errors:
                    print(f"    ERROR: {e}", file=sys.stderr)

        return 0 if (val_ok is None or val_ok) else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
