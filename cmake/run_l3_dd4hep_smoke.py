#!/usr/bin/env python3
"""End-to-end CTest smoke test: L3 parametric/synthetic build -> SQLite -> DD4hep check + geoPluginRun."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", type=Path, required=True)
    ap.add_argument("--build-dir", type=Path, required=True)
    ap.add_argument("--check-bin", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.build_dir / "Testing"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / "l3_lep2_smoke.sqlite"

    for extra in (
        args.source_dir / "common" / "python",
        args.source_dir / "experiments" / "l3" / "tools",
    ):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))

    from l3geo2db.converter import build_l3_db

    # 1. Build self-contained L3 LEP2 SQLite DB (zero EOS required) and validate
    summary = build_l3_db(db_path, epoch="lep2", validate=True, overwrite=True)
    if summary.n_validation_errors != 0:
        raise RuntimeError(f"L3 DB validation failed with {summary.n_validation_errors} errors")

    # 2. Run standalone C++ DD4hep check binary (0.50 T solenoid + overlap check)
    run(
        [
            str(args.check_bin),
            "--db",
            str(db_path),
            "--experiment",
            "l3",
            "--tag",
            "l3_lep2",
            "--expect-bz",
            "0.5",
            "--check-overlaps",
        ]
    )

    # 3. Source thislepacy.sh and validate compact XML via geoPluginRun (if available)
    if shutil.which("geoPluginRun"):
        setup_sh = args.build_dir / "thislepacy.sh"
        compact_xml = args.source_dir / "experiments" / "l3" / "compact" / "L3.xml"
        shell_cmd = (
            f'source "{setup_sh}" && '
            f'L3_SQLITE_DB="{db_path}" '
            f'geoPluginRun -input "{compact_xml}" '
            f"-plugin DD4hep_DetectorCheck -geometry -structure"
        )
        run(["bash", "-c", shell_cmd])
    else:
        print("Skipping geoPluginRun check (geoPluginRun not on PATH)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
