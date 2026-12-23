#!/usr/bin/env python3
"""End-to-end CTest smoke test: synthetic OPAL ZEBRA FZ -> SQLite -> DD4hep C++ check + geoPluginRun."""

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
    fx_path = out_dir / "mini_opal_smoke.fxinit"
    db_path = out_dir / "mini_opal_smoke.sqlite"

    for extra in (
        args.source_dir / "common" / "python",
        args.source_dir / "experiments" / "opal" / "tools",
        args.source_dir / "experiments" / "opal" / "tests",
    ):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))

    from gopal2db.converter import convert_opal_to_db
    from lepacy_db.database import LepacyDatabase
    from lepacy_db.validate import validate_database
    from test_gopal2db import write_synthetic_fxinit

    # 1. Generate synthetic OPAL .fxinit and convert -> canonical SQLite (tag matches OPAL.xml)
    write_synthetic_fxinit(fx_path)
    convert_opal_to_db(fx_path, db_path, tag="opal_fullg142")
    with LepacyDatabase.open(db_path) as db:
        report = validate_database(db)
    if not report.ok:
        raise RuntimeError(f"Synthetic OPAL DB validation failed: {report.errors}")

    # 2. Run standalone C++ DD4hep check binary (0.435 T solenoid check)
    run(
        [
            str(args.check_bin),
            "--db",
            str(db_path),
            "--experiment",
            "opal",
            "--tag",
            "opal_fullg142",
            "--expect-bz",
            "0.435",
        ]
    )

    # 3. Source thislepacy.sh and validate compact XML via geoPluginRun (if available)
    if shutil.which("geoPluginRun"):
        setup_sh = args.build_dir / "thislepacy.sh"
        compact_xml = args.source_dir / "experiments" / "opal" / "compact" / "OPAL.xml"
        shell_cmd = (
            f'source "{setup_sh}" && '
            f'OPAL_SQLITE_DB="{db_path}" '
            f'geoPluginRun -input "{compact_xml}" '
            f"-plugin DD4hep_DetectorCheck -geometry -structure"
        )
        run(["bash", "-c", shell_cmd])
    else:
        print("Skipping geoPluginRun check (geoPluginRun not on PATH)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
