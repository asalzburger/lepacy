"""Command-line interface for DELPHI CARGO ASCII -> LEPacy SQLite conversion."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from lepacy_db.database import LepacyDatabase
from lepacy_db.validate import validate_database

from .converter import convert_cargo_to_db


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="cargo2db",
        description="Convert DELPHI CARGO ASCII geometry files (.asc) to a canonical LEPacy SQLite DB.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    conv = sub.add_parser("convert", help="Convert one or more CARGO .asc files into SQLite.")
    conv.add_argument("inputs", nargs="+", type=Path, help="Input CARGO .asc file(s) (base first, then updates).")
    conv.add_argument("-o", "--output", required=True, type=Path, help="Output SQLite DB path.")
    conv.add_argument("--tag", default="va0u_98a", help="Epoch tag to write (default: va0u_98a).")
    conv.add_argument(
        "--description",
        default="DELPHI detector geometry converted from CARGO ASCII",
        help="Human-readable epoch description.",
    )
    conv.add_argument(
        "--vp",
        default=None,
        help="Optional validity point filter (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS).",
    )
    conv.add_argument(
        "--subsystems",
        default=None,
        help="Optional comma-separated subsystem filter (e.g. BEA,VD,TPC1).",
    )
    conv.add_argument(
        "--validate",
        action="store_true",
        help="Run lepacy-db validation immediately after writing.",
    )
    conv.add_argument(
        "--json",
        action="store_true",
        help="Print conversion stats as JSON.",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    if args.command == "convert":
        subsystems = (
            {s.strip() for s in args.subsystems.split(",") if s.strip()}
            if args.subsystems
            else None
        )
        stats = convert_cargo_to_db(
            args.inputs,
            args.output,
            tag=args.tag,
            description=args.description,
            vp=args.vp,
            subsystems=subsystems,
            overwrite=True,
        )
        payload = {
            "output": str(args.output),
            "tag": args.tag,
            "materials": stats.materials_written,
            "solids": stats.solids_written,
            "boolean_ops": stats.booleans_written,
            "logical_volumes": stats.logical_volumes_written,
            "placements": stats.placements_written,
            "shared_repl_placements": stats.shared_repl_placements,
            "sensing_devices": stats.sensing_devices_written,
            "calb_skipped": stats.calb_skipped,
            "vp_skipped": stats.vp_skipped,
            "unresolved_repls": len(stats.unresolved_repls),
            "missing_materials": sorted(stats.missing_materials),
            "synthesized_parents": len(stats.synthesized_parents),
        }

        val_ok = True
        if args.validate:
            with LepacyDatabase.open(args.output, read_only=True) as db:
                rep = validate_database(db)
            payload["validation_ok"] = rep.ok
            payload["validation_errors"] = rep.errors
            payload["validation_warnings"] = rep.warnings
            val_ok = rep.ok

        if args.json:
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            print(f"Wrote DELPHI geometry to {args.output} (tag={args.tag})")
            print(
                f"  materials={stats.materials_written}, solids={stats.solids_written}, "
                f"booleans={stats.booleans_written}, logical_volumes={stats.logical_volumes_written}, "
                f"placements={stats.placements_written} (shared *REPL={stats.shared_repl_placements}), "
                f"sensing_devices={stats.sensing_devices_written}"
            )
            print(
                f"  calb_skipped={stats.calb_skipped}, vp_skipped={stats.vp_skipped}, "
                f"unresolved_repls={len(stats.unresolved_repls)}, "
                f"missing_materials={len(stats.missing_materials)}, "
                f"synthesized_parents={len(stats.synthesized_parents)}"
            )
            if stats.unresolved_repls:
                print("  WARNING unresolved *REPL examples:", stats.unresolved_repls[:5])
            if stats.missing_materials:
                print("  WARNING synthesized missing materials:", sorted(stats.missing_materials))
            if args.validate:
                status = "OK" if val_ok else f"FAILED ({len(payload['validation_errors'])} errors)"
                print(f"  validation: {status}")
                for err in payload.get("validation_errors", [])[:20]:
                    print(f"    ERROR: {err}")

        return 0 if val_ok else 1

    return 2
