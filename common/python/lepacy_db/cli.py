"""Command-line interface for inspecting and validating LEPacy SQLite databases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .database import LepacyDatabase
from .validate import validate_database


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lepacy-db",
        description="Inspect, validate, and export LEPacy canonical SQLite geometry databases.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sum = sub.add_parser("summary", help="Print JSON summary of epochs, shapes, and subsystems.")
    p_sum.add_argument("db", type=Path, help="Path to SQLite database.")

    p_val = sub.add_parser("validate", help="Run full schema, DAG, shape, and transform validation.")
    p_val.add_argument("db", type=Path, help="Path to SQLite database.")
    p_val.add_argument("--rot-tol", type=float, default=1e-4, help="Orthogonality tolerance for R^T R - I.")

    p_dump = sub.add_parser("dump-json", help="Export an epoch (or subsystem slice) as deterministic JSON.")
    p_dump.add_argument("db", type=Path, help="Path to SQLite database.")
    p_dump.add_argument("--epoch", required=True, help="Epoch tag to export.")
    p_dump.add_argument("--experiment", default=None, help="Experiment name if tag is shared across experiments.")
    p_dump.add_argument("--subsystem", default=None, help="Optional subsystem filter (e.g. BEA*, VDET).")
    p_dump.add_argument("--mode", choices=("raw", "clean"), default="clean", help="Placement mode.")
    p_dump.add_argument("-o", "--output", type=Path, default=None, help="Optional output file (default stdout).")

    args = parser.parse_args(argv)

    with LepacyDatabase.open(args.db, read_only=True) as db:
        if args.command == "summary":
            print(json.dumps(db.summary(), indent=2, sort_keys=True))
            return 0

        if args.command == "validate":
            report = validate_database(db, rot_tol=args.rot_tol)
            for w in report.warnings:
                print(f"WARNING: {w}", file=sys.stderr)
            for e in report.errors:
                print(f"ERROR: {e}", file=sys.stderr)
            if report.ok:
                print(f"OK: {args.db} passed all validation checks.")
                return 0
            print(f"FAILED: {len(report.errors)} error(s) found.", file=sys.stderr)
            return 1

        if args.command == "dump-json":
            data = db.dump_epoch_dict(
                args.epoch,
                experiment=args.experiment,
                subsystem=args.subsystem,
                mode=args.mode,
            )
            payload = json.dumps(data, indent=2, sort_keys=True) + "\n"
            if args.output is not None:
                args.output.write_text(payload, encoding="utf-8")
            else:
                sys.stdout.write(payload)
            return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
