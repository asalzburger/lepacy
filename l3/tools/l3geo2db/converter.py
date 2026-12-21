"""Orchestrate L3 DBL3/RZ + NIM A geometry conversion into LEPacy SQLite DB."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lepacy_db.database import LepacyDatabase
from lepacy_db.models import Epoch
from lepacy_db.validate import validate_database

from .dbl3_rz import L3DBL3Params, extract_l3_dbl3
from .materials import populate_l3_materials
from .subdetectors import populate_l3_geometry


VALID_EPOCHS = ("lep2", "lep1", "1999", "1994", "1991")


@dataclass
class BuildSummary:
    """Summary statistics from an L3 SQLite geometry build."""

    output_path: str
    epoch_tag: str
    source_mode: str
    dbl3_dir: str | None
    banks_loaded: list[str]
    subsystems: list[str]
    n_solids: int
    n_logical_volumes: int
    n_placements: int
    n_sensitive_volumes: int
    n_alignments: int
    n_validation_errors: int
    n_validation_warnings: int


def _resolve_epoch_flags(epoch: str, dbl3_year: str | None) -> tuple[str, bool, bool, bool, bool, str]:
    """Return (tag, has_smd, has_slum, has_muf, has_egap, description)."""
    ep = epoch.lower().strip()
    if ep == "auto" and dbl3_year:
        try:
            yr = int(dbl3_year)
            full_yr = 2000 + yr if yr < 50 else 1900 + yr
        except ValueError:
            full_yr = 1999
        tag = f"l3_{full_yr}"
        has_smd = full_yr >= 1993
        has_slum = full_yr >= 1993
        has_muf = full_yr >= 1995
        has_egap = full_yr >= 1996
        desc = f"L3 {full_yr} as-built geometry (CERN EOS DBL3/{dbl3_year} + NIM A)"
        return tag, has_smd, has_slum, has_muf, has_egap, desc

    if ep in ("lep2", "1999", "2000"):
        tag = "l3_1999" if (ep == "1999" or dbl3_year == "99") else "l3_lep2"
        return (
            tag,
            True,
            True,
            True,
            True,
            "L3 LEP2 (1996-2000) full detector with SMD, EGAP, MUF, and SLUM",
        )
    if ep in ("1994",):
        return (
            "l3_1994",
            True,
            True,
            False,
            False,
            "L3 1994 LEP1+SMD/SLUM configuration (pre-FBSM/EGAP)",
        )
    if ep in ("lep1", "1991", "1990", "1992"):
        tag = f"l3_{ep}" if ep.isdigit() else "l3_lep1"
        return (
            tag,
            False,
            False,
            False,
            False,
            "L3 LEP1 baseline (1990-1992) configuration (pre-SMD/SLUM/MUF/EGAP)",
        )
    raise ValueError(f"Unsupported L3 epoch {epoch!r}; choose from 'auto', 'lep2', 'lep1', '1999', '1994', '1991'")


def build_l3_db(
    output_path: str | Path,
    *,
    epoch: str = "lep2",
    dbl3_dir: str | Path | None = None,
    tag: str | None = None,
    validate: bool = True,
    overwrite: bool = True,
) -> BuildSummary:
    """Build a canonical LEPacy SQLite geometry database for the L3 detector.

    When ``dbl3_dir`` is provided (e.g. ``/Users/salzburg/eos/experiment/l3/castor2015/db/99``),
    as-built geometry and optical survey parameters are read directly from the
    CERNLIB ZEBRA RZ DBL3 files via :func:`extract_l3_dbl3`. Otherwise curated
    1999 nominal + NIM A parameters are used for reproducible offline/CI builds.
    """
    params: L3DBL3Params
    if dbl3_dir is not None:
        params = extract_l3_dbl3(dbl3_dir)
        ep_arg = "auto" if epoch == "auto" else epoch
    else:
        params = L3DBL3Params(source_mode="parametric")
        ep_arg = "lep2" if epoch == "auto" else epoch

    resolved_tag, has_smd, has_slum, has_muf, has_egap, desc = _resolve_epoch_flags(ep_arg, params.dbl3_year)
    if tag:
        resolved_tag = tag

    meta: dict[str, str] = {
        "experiment": "l3",
        "builder": "l3geo2db",
        "source_mode": params.source_mode,
        "dbl3_summary_json": json.dumps(params.to_metadata_dict(), sort_keys=True),
    }
    if params.dbl3_dir:
        meta["dbl3_dir"] = params.dbl3_dir

    out_str = str(output_path)
    with LepacyDatabase.create(output_path, overwrite=overwrite, metadata=meta) as db:
        epoch_id = db.add_epoch(
            Epoch(
                experiment="l3",
                tag=resolved_tag,
                description=desc,
                valid_from="1999-01-01T00:00:00Z" if has_egap else ("1994-01-01T00:00:00Z" if has_smd else "1990-01-01T00:00:00Z"),
                valid_to="2000-11-02T00:00:00Z" if has_egap else ("1994-12-31T23:59:59Z" if has_smd else "1992-12-31T23:59:59Z"),
                setup_codes={
                    "SMD": 1 if has_smd else 0,
                    "TEC": 1,
                    "BGO": 1,
                    "EGAP": 1 if has_egap else 0,
                    "SCNT": 1,
                    "HCAL": 1,
                    "MUFT": 1,
                    "MUB": 1,
                    "MUF": 1 if has_muf else 0,
                    "LUMI": 1,
                    "SLUM": 1 if has_slum else 0,
                },
                source_info=(
                    f"CERN EOS DBL3/RZ ({params.dbl3_dir}) + NIM A 289/340/351/381/383/406"
                    if params.dbl3_dir
                    else "NIM A 289/340/351/381/383/406 + 1999 DBL3 nominal survey"
                ),
            )
        )

        populate_l3_materials(db, epoch_id)
        subsystems = populate_l3_geometry(
            db,
            epoch_id,
            params,
            has_smd=has_smd,
            has_slum=has_slum,
            has_muf=has_muf,
            has_egap=has_egap,
        )
        db.commit()

        n_solids = db.conn.execute("SELECT COUNT(*) FROM solids WHERE epoch_id = ?", (epoch_id,)).fetchone()[0]
        n_lvols = db.conn.execute("SELECT COUNT(*) FROM logical_volumes WHERE epoch_id = ?", (epoch_id,)).fetchone()[0]
        n_places = db.conn.execute("SELECT COUNT(*) FROM placements WHERE epoch_id = ?", (epoch_id,)).fetchone()[0]
        n_sens = db.conn.execute(
            "SELECT COUNT(*) FROM logical_volumes WHERE epoch_id = ? AND is_sensitive = 1", (epoch_id,)
        ).fetchone()[0]
        n_align = db.conn.execute("SELECT COUNT(*) FROM alignments WHERE epoch_id = ?", (epoch_id,)).fetchone()[0]

        n_err = 0
        n_warn = 0
        if validate:
            report = validate_database(db)
            n_err = len(report.errors)
            n_warn = len(report.warnings)
            if report.errors:
                raise RuntimeError(f"L3 SQLite validation failed with {n_err} errors: {report.errors[:5]}")

    return BuildSummary(
        output_path=out_str,
        epoch_tag=resolved_tag,
        source_mode=params.source_mode,
        dbl3_dir=params.dbl3_dir,
        banks_loaded=list(params.banks_loaded),
        subsystems=subsystems,
        n_solids=int(n_solids),
        n_logical_volumes=int(n_lvols),
        n_placements=int(n_places),
        n_sensitive_volumes=int(n_sens),
        n_alignments=int(n_align),
        n_validation_errors=n_err,
        n_validation_warnings=n_warn,
    )
