#!/usr/bin/env python3
"""End-to-end CTest smoke test: CARGO fixture -> SQLite -> DD4hep C++ check + geoPluginRun."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], *, env: dict[str, str] | None = None) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, env=env, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source-dir", type=Path, required=True)
    ap.add_argument("--build-dir", type=Path, required=True)
    ap.add_argument("--check-bin", type=Path, required=True)
    args = ap.parse_args()

    out_dir = args.build_dir / "Testing"
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / "mini_delphi_smoke.sqlite"

    fixtures = args.source_dir / "experiments" / "delphi" / "tests" / "fixtures"
    py_env = os.environ.copy()
    py_env["PYTHONPATH"] = os.pathsep.join(
        [
            str(args.source_dir / "common" / "python"),
            str(args.source_dir / "experiments" / "delphi" / "tools"),
        ]
        + ([py_env["PYTHONPATH"]] if py_env.get("PYTHONPATH") else [])
    )

    # 1. Convert mini DELPHI CARGO fixture -> canonical SQLite (tag matches DELPHI.xml)
    run(
        [
            sys.executable,
            "-m",
            "cargo2db",
            "convert",
            str(fixtures / "mini_delphi.asc"),
            str(fixtures / "mini_delphi_update.asc"),
            "-o",
            str(db_path),
            "--tag",
            "va0u_99",
            "--validate",
        ],
        env=py_env,
    )

    # 2. Run standalone C++ DD4hep check binary
    run(
        [
            str(args.check_bin),
            "--db",
            str(db_path),
            "--experiment",
            "delphi",
            "--tag",
            "va0u_99",
            "--expect-bz",
            "1.23",
        ]
    )

    # 3. Source thislepacy.sh and validate compact XML via geoPluginRun (if available)
    if shutil.which("geoPluginRun"):
        setup_sh = args.build_dir / "thislepacy.sh"
        compact_xml = args.source_dir / "experiments" / "delphi" / "compact" / "DELPHI.xml"
        shell_cmd = (
            f'source "{setup_sh}" && '
            f'DELPHI_SQLITE_DB="{db_path}" '
            f'geoPluginRun -input "{compact_xml}" '
            f"-plugin DD4hep_DetectorCheck -geometry -structure"
        )
        run(["bash", "-c", shell_cmd])
    else:
        print("Skipping geoPluginRun check (geoPluginRun not on PATH)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
