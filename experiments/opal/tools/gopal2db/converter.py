"""Convert decoded OPAL GEANT3 ZEBRA FZ geometry into a canonical LEPacy SQLite DB."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lepacy_db.database import LepacyDatabase
from lepacy_db.models import (
    Element,
    Epoch,
    LogicalVolume,
    MagneticField,
    Material,
    MaterialComponent,
    Placement,
    Solid,
    TrackingMedium,
    Transform3D,
)

from .geant3_zebra import (
    CM_TO_MM,
    Z_TO_SYMBOL,
    G3Geometry,
    G3Volume,
    decode_geant3_geometry,
    expand_division,
    lower_geant3_zebra_shape,
)
from .zebra_fz import load_zebra_fz

# OPAL nominal warm solenoid field (GUFLD + GOFLD: FLDFAC=-1.0055 * 4.326/4.00 => 4.3498 kG)
OPAL_SOLENOID_BZ_T = 0.435
OPAL_SOLENOID_RMAX_MM = 2037.5
OPAL_SOLENOID_ZMAX_MM = 3067.5

# Trackers vs Calorimeters across all 17 OPAL JSET sensitive detector sets
OPAL_TRACKER_SETS = frozenset({"SI", "CV", "CJ", "CZ", "TB", "TE", "MB", "ME"})
OPAL_CALORIMETER_SETS = frozenset({"PB", "PE", "EB", "EE", "HB", "HE", "HP", "FD", "SW"})
OPAL_ACTIVE_SETS = OPAL_TRACKER_SETS | OPAL_CALORIMETER_SETS

# Multi-subdetector transparent master containers kept under subsystem "OPAL"
# so DD4hep's recursive transparent-container unwrapper separates nested subdetectors cleanly.
OPAL_CONTAINER_VOLS = frozenset({"OPAL", "BRL-", "C", "CTP-", "ECA-", "FDL-", "FDR-"})

# Prefix fallback for purely passive volumes (volumes with no sensitive descendants)
_PASSIVE_PREFIX_RULES: tuple[tuple[str, str], ...] = (
    ("BTU", "BP"),
    ("BP", "BP"),
    ("BEA", "BP"),
    ("BIS", "BP"),
    ("BMT", "BP"),
    ("COI", "CO"),
    ("CP", "CO"),
    ("CL", "CO"),
    ("SI", "SI"),
    ("CV", "CV"),
    ("CJ", "CJ"),
    ("CC", "CJ"),
    ("CZ", "CZ"),
    ("TB", "TB"),
    ("TP", "TB"),
    ("TE", "TE"),
    ("PB", "PB"),
    ("PI", "PB"),
    ("PO", "PB"),
    ("PE", "PE"),
    ("EB", "EB"),
    ("EE", "EE"),
    ("HB", "HB"),
    ("HS", "HB"),
    ("HR", "HB"),
    ("HE", "HE"),
    ("HP", "HP"),
    ("MB", "MB"),
    ("ME", "ME"),
    ("FD", "FD"),
    ("FE", "FD"),
    ("FP", "FD"),
    ("FB", "FD"),
    ("FK", "FD"),
    ("FL", "FD"),
    ("FF", "FD"),
    ("SW", "SW"),
)

# Approximate LEP year mapping for OPAL fullg<NNN> releases (from gopag144.car HISTORG)
_VERSION_YEAR: dict[int, int] = {
    124: 1990,
    125: 1991,
    126: 1991,
    127: 1992,
    128: 1992,
    129: 1993,
    130: 1993,
    131: 1994,
    132: 1994,
    133: 1995,
    134: 1995,
    136: 1996,
    137: 1997,
    138: 1997,
    140: 1998,
    141: 1999,
    142: 2000,
    143: 2000,
    144: 2000,
}


@dataclass
class ConversionSummary:
    tag: str
    root_volume: str
    materials: int
    tracking_media: int
    solids: int
    logical_volumes: int
    sensitive_volumes: int
    placements: int
    magnetic_fields: int
    subsystems: dict[str, int]


def _orthonormalize_3x3(r: tuple[float, ...]) -> tuple[float, ...]:
    """Re-orthonormalize a single-precision GEANT3 3x3 matrix preserving handedness (det +/-1)."""
    # Extract columns c0, c1, c2
    c0 = [r[0], r[3], r[6]]
    c1 = [r[1], r[4], r[7]]
    c2 = [r[2], r[5], r[8]]

    def _dot(a: list[float], b: list[float]) -> float:
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    def _norm(a: list[float]) -> list[float]:
        n = math.sqrt(_dot(a, a))
        return [x / n for x in a] if n > 0 else [1.0, 0.0, 0.0]

    def _cross(a: list[float], b: list[float]) -> list[float]:
        return [
            a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0],
        ]

    # Handedness sign from original determinant
    orig_det = _dot(c0, _cross(c1, c2))
    sign = -1.0 if orig_det < 0.0 else 1.0

    u0 = _norm(c0)
    proj = _dot(c1, u0)
    u1 = _norm([c1[i] - proj * u0[i] for i in range(3)])
    u2 = _cross(u0, u1)
    if sign < 0.0:
        u2 = [-x for x in u2]

    return (
        u0[0], u1[0], u2[0],
        u0[1], u1[1], u2[1],
        u0[2], u1[2], u2[2],
    )


def _infer_passive_subsystem(vname: str) -> str:
    up = vname.upper()
    for prefix, sub in _PASSIVE_PREFIX_RULES:
        if up.startswith(prefix):
            return sub
    return "OPAL"


def _compute_volume_subsystems(
    geom: G3Geometry,
    *,
    v143_fkls_passive: bool = True,
) -> tuple[dict[int, str], dict[int, tuple[bool, str]]]:
    """Assign each GEANT3 volume a canonical OPAL subsystem and sensitivity status."""
    sens_set_by_vol: dict[int, str] = {}
    for set_name, vol_names in geom.sets.items():
        for vn in vol_names:
            if v143_fkls_passive and vn == "FKLS":
                continue
            vidx = geom.vol_idx_by_name.get(vn)
            if vidx is not None:
                sens_set_by_vol[vidx] = set_name

    # Collect direct children of each volume for bottom-up sensitive-set propagation
    children: dict[int, list[int]] = defaultdict(list)
    for vidx, vol in geom.volumes.items():
        for pl in vol.placements:
            children[vidx].append(pl.child_vol_idx)
        if vol.division is not None:
            children[vidx].append(vol.division.child_vol_idx)

    memo_sets: dict[int, frozenset[str]] = {}

    def _descendant_sets(vidx: int, visiting: set[int]) -> frozenset[str]:
        if vidx in memo_sets:
            return memo_sets[vidx]
        if vidx in visiting:
            return frozenset()
        visiting.add(vidx)
        found: set[str] = set()
        if vidx in sens_set_by_vol:
            found.add(sens_set_by_vol[vidx])
        for cidx in children.get(vidx, ()):
            found.update(_descendant_sets(cidx, visiting))
        visiting.remove(vidx)
        res = frozenset(found)
        memo_sets[vidx] = res
        return res

    sub_by_vol: dict[int, str] = {}
    sens_by_vol: dict[int, tuple[bool, str]] = {}
    for vidx, vol in geom.volumes.items():
        if vidx in sens_set_by_vol:
            sname = sens_set_by_vol[vidx]
            stype = "tracker" if sname in OPAL_TRACKER_SETS else "calorimeter"
            sens_by_vol[vidx] = (True, stype)
        else:
            sens_by_vol[vidx] = (False, "")

        if vol.name in OPAL_CONTAINER_VOLS:
            sub_by_vol[vidx] = "OPAL"
        elif vidx in sens_set_by_vol:
            sub_by_vol[vidx] = sens_set_by_vol[vidx]
        else:
            dsets = _descendant_sets(vidx, set())
            if len(dsets) == 1:
                sub_by_vol[vidx] = next(iter(dsets))
            else:
                sub_by_vol[vidx] = _infer_passive_subsystem(vol.name)

    return sub_by_vol, sens_by_vol


def _infer_tag_and_year(source_path: str | Path | None, tag: str | None) -> tuple[str, int | None]:
    if source_path is None:
        return tag or "opal_synthetic", None
    stem = Path(source_path).stem
    m = re.search(r"fullg(\d+)", stem, re.IGNORECASE)
    ver = int(m.group(1)) if m else None
    inferred_tag = tag or (f"opal_fullg{ver}" if ver is not None else f"opal_{stem}")
    return inferred_tag, (_VERSION_YEAR.get(ver) if ver is not None else None)


def _quantize_shape_key(ish: int, params_cm: list[float]) -> tuple[int, tuple[int, ...]]:
    return (ish, tuple(int(round(x * 1e4)) for x in params_cm))


def convert_g3_geometry_to_db(
    geom: G3Geometry,
    out_db: str | Path,
    *,
    tag: str = "opal_fullg142",
    year: int | None = 2000,
    source_info: str = "",
    root_name: str = "OPAL",
    v143_fkls_passive: bool = True,
) -> ConversionSummary:
    """Write a decoded ``G3Geometry`` into a canonical LEPacy SQLite DB."""
    if root_name not in geom.vol_idx_by_name:
        raise ValueError(f"Root volume '{root_name}' not found in GEANT3 JVOLUM")

    out_path = Path(out_db)
    if out_path.exists():
        out_path.unlink()

    sub_by_vol, sens_by_vol = _compute_volume_subsystems(geom, v143_fkls_passive=v143_fkls_passive)

    with LepacyDatabase.create(out_path) as db:
        epoch_id = db.add_epoch(
            Epoch(
                experiment="opal",
                tag=tag,
                description=f"OPAL GOPAL GEANT3 geometry ({tag})",
                valid_from=f"{year}-01-01" if year is not None else None,
                valid_to=f"{year}-12-31" if year is not None else None,
                source_info=source_info or tag,
            )
        )

        # 1. Elements & Materials (JMATE)
        registered_elements: set[str] = set()

        def _ensure_element(z_val: float, a_val: float) -> str:
            zi = max(1, int(round(z_val)))
            sym = Z_TO_SYMBOL.get(zi, f"El{zi}")
            if sym not in registered_elements:
                db.add_element(Element(symbol=sym, name=sym, z=float(zi), a=max(1.008, a_val)))
                registered_elements.add(sym)
            return sym

        mat_name_by_id: dict[int, str] = {}
        used_mat_names: set[str] = set()
        for mate_id, gmat in sorted(geom.materials.items()):
            base_name = gmat.name or f"MAT_{mate_id}"
            mname = base_name
            if mname in used_mat_names:
                mname = f"{base_name}_m{mate_id}"
            used_mat_names.add(mname)

            is_vac = gmat.density_g_cm3 <= 1e-12 or gmat.z < 0.5
            state = "vacuum" if is_vac else ("gas" if gmat.density_g_cm3 < 0.05 else "solid")
            is_mix = len(gmat.components) > 1 and not is_vac

            comps: list[MaterialComponent] = []
            if is_mix:
                merged: dict[str, tuple[float, float]] = {}
                for ca, cz, cw in gmat.components:
                    sym = _ensure_element(cz, ca)
                    prev_w, prev_a = merged.get(sym, (0.0, ca))
                    merged[sym] = (prev_w + cw, prev_a)
                for sym, (wfrac, _) in merged.items():
                    comps.append(
                        MaterialComponent(
                            component_type="element",
                            component_name=sym,
                            fraction=wfrac,
                            frac_type="mass",
                        )
                    )

            db.add_material(
                epoch_id,
                Material(
                    name=mname,
                    density_g_cm3=max(0.0, gmat.density_g_cm3),
                    state=state,
                    radlen_mm=gmat.radlen_mm,
                    intlen_mm=gmat.intlen_mm,
                    is_mixture=is_mix,
                    a_eff=None if is_mix else (gmat.a if gmat.a > 0 else None),
                    z_eff=None if is_mix else (gmat.z if gmat.z > 0 else None),
                    components=comps,
                ),
            )
            mat_name_by_id[mate_id] = mname

        fallback_mat_name = mat_name_by_id.get(15) or next(iter(mat_name_by_id.values()))

        # 2. Tracking Media (JTMED)
        tmed_name_by_id: dict[int, str] = {}
        tmed_mat_name: dict[int, str] = {}
        used_tmed_names: set[str] = set()
        for tid, gtm in sorted(geom.media.items()):
            mname = mat_name_by_id.get(gtm.mate_id, fallback_mat_name)
            tname = gtm.name or f"TMED_{tid}"
            if tname in used_tmed_names:
                tname = f"{tname}_t{tid}"
            used_tmed_names.add(tname)
            db.add_tracking_medium(
                epoch_id,
                TrackingMedium(
                    name=tname,
                    material_name=mname,
                    is_sensitive=gtm.isvol != 0,
                    field_flag=gtm.ifield,
                    field_max_t=gtm.field_max_t,
                    tmaxfd_deg=gtm.tmaxfd_deg,
                    stemax_mm=gtm.stemax_mm if gtm.stemax_mm > 0 else None,
                    deemax=gtm.deemax if gtm.deemax > 0 else None,
                    epsil_mm=gtm.epsil_mm if gtm.epsil_mm > 0 else None,
                    stmin_mm=gtm.stmin_mm if gtm.stmin_mm > 0 else None,
                ),
            )
            tmed_name_by_id[tid] = tname
            tmed_mat_name[tid] = mname

        # 3. Pre-orthonormalized rotation cache
        rot_cache: dict[int, tuple[float, ...]] = {
            rid: _orthonormalize_3x3(mat) for rid, mat in geom.rotations.items()
        }

        # 4. Recursive DAG construction from root `OPAL`
        # Keyed by (vol_idx, effective_ish, quantized_params_cm) -> lv_name
        lv_cache: dict[tuple[int, int, tuple[int, ...]], str] = {}
        used_solid_names: set[str] = set()
        used_lv_names: set[str] = set()
        n_solids = 0
        n_lvs = 0
        n_sens_lvs = 0
        n_placements = 0
        sub_counts: dict[str, int] = defaultdict(int)

        def _alloc_name(base: str, used: set[str], suffix_prefix: str) -> str:
            if base not in used:
                used.add(base)
                return base
            k = 1
            while True:
                cand = f"{base}__{suffix_prefix}{k}"
                if cand not in used:
                    used.add(cand)
                    return cand
                k += 1

        def _build_volume(
            vol_idx: int,
            eff_ish: int | None = None,
            eff_params_cm: list[float] | None = None,
        ) -> str:
            nonlocal n_solids, n_lvs, n_sens_lvs, n_placements
            vol: G3Volume = geom.volumes[vol_idx]
            ish = eff_ish if eff_ish is not None else vol.ish
            params_cm = list(eff_params_cm) if eff_params_cm is not None else list(vol.params_cm)
            qkey = _quantize_shape_key(ish, params_cm)
            cache_key = (vol_idx, qkey[0], qkey[1])
            if cache_key in lv_cache:
                return lv_cache[cache_key]

            shape_type, shape_params = lower_geant3_zebra_shape(ish, params_cm)
            sname = _alloc_name(f"{vol.name}_sol", used_solid_names, "s")
            db.add_solid(
                epoch_id,
                Solid(
                    name=sname,
                    shape_type=shape_type,
                    params=shape_params,
                ),
            )
            n_solids += 1

            sub = sub_by_vol.get(vol_idx, "OPAL")
            is_sens, stype = sens_by_vol.get(vol_idx, (False, ""))
            mname = tmed_mat_name.get(vol.tmed_id, fallback_mat_name)
            tname = tmed_name_by_id.get(vol.tmed_id)

            lv_name = _alloc_name(vol.name, used_lv_names, "p")
            db.add_logical_volume(
                epoch_id,
                LogicalVolume(
                    name=lv_name,
                    subsystem=sub,
                    solid_name=sname,
                    material_name=mname,
                    medium_name=tname,
                    is_sensitive=is_sens,
                    sensitive_type=stype if is_sens else None,
                    source_path=f"opal/{sub}/{vol.name}",
                ),
            )
            lv_cache[cache_key] = lv_name
            n_lvs += 1
            sub_counts[sub] += 1
            if is_sens:
                n_sens_lvs += 1

            # Expand explicit GSPOS/GSPOSP children
            if vol.placements:
                for pl in vol.placements:
                    cvol = geom.volumes.get(pl.child_vol_idx)
                    if cvol is None:
                        continue
                    c_params = pl.override_params_cm if pl.override_params_cm is not None else cvol.params_cm
                    if not c_params:
                        continue
                    child_lv_name = _build_volume(pl.child_vol_idx, cvol.ish, c_params)
                    rot = rot_cache.get(pl.rot_id, (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0))
                    xform = Transform3D(
                        tx=pl.tx_cm * CM_TO_MM,
                        ty=pl.ty_cm * CM_TO_MM,
                        tz=pl.tz_cm * CM_TO_MM,
                        r00=rot[0], r01=rot[1], r02=rot[2],
                        r10=rot[3], r11=rot[4], r12=rot[5],
                        r20=rot[6], r21=rot[7], r22=rot[8],
                    )
                    db.add_placement(
                        epoch_id,
                        Placement(
                            parent_vol_name=lv_name,
                            child_vol_name=child_lv_name,
                            copy_no=pl.copy_no,
                            name=f"{cvol.name}_{pl.copy_no}",
                            transform=xform,
                            only_flag="ONLY" if pl.only else "MANY",
                        ),
                    )
                    n_placements += 1

            # Expand GSDVN/GSDVT divisions
            elif vol.division is not None:
                div = vol.division
                cvol = geom.volumes.get(div.child_vol_idx)
                if cvol is not None:
                    c_ish, c_params, slice_xforms = expand_division(ish, params_cm, div)
                    child_lv_name = _build_volume(div.child_vol_idx, c_ish, c_params)
                    for idx_slice, ((tx_cm, ty_cm, tz_cm), rot) in enumerate(slice_xforms, start=1):
                        xform = Transform3D(
                            tx=tx_cm * CM_TO_MM,
                            ty=ty_cm * CM_TO_MM,
                            tz=tz_cm * CM_TO_MM,
                            r00=rot[0], r01=rot[1], r02=rot[2],
                            r10=rot[3], r11=rot[4], r12=rot[5],
                            r20=rot[6], r21=rot[7], r22=rot[8],
                        )
                        db.add_placement(
                            epoch_id,
                            Placement(
                                parent_vol_name=lv_name,
                                child_vol_name=child_lv_name,
                                copy_no=idx_slice,
                                name=f"{cvol.name}_{idx_slice}",
                                transform=xform,
                                only_flag="ONLY",
                            ),
                        )
                        n_placements += 1

            return lv_name

        root_idx = geom.vol_idx_by_name[root_name]
        root_lv_name = _build_volume(root_idx)
        db.add_placement(
            epoch_id,
            Placement(
                parent_vol_name=None,
                child_vol_name=root_lv_name,
                copy_no=1,
                name=root_name,
                transform=Transform3D.identity(),
                only_flag="ONLY",
            ),
        )
        n_placements += 1

        # 5. OPAL 0.435 T warm aluminum solenoid field
        db.add_magnetic_field(
            epoch_id,
            MagneticField(
                name="OPAL_Solenoid",
                field_type="solenoid_uniform",
                bz=OPAL_SOLENOID_BZ_T,
                r_max_mm=OPAL_SOLENOID_RMAX_MM,
                z_min_mm=-OPAL_SOLENOID_ZMAX_MM,
                z_max_mm=OPAL_SOLENOID_ZMAX_MM,
            ),
        )

    return ConversionSummary(
        tag=tag,
        root_volume=root_name,
        materials=len(mat_name_by_id),
        tracking_media=len(tmed_name_by_id),
        solids=n_solids,
        logical_volumes=n_lvs,
        sensitive_volumes=n_sens_lvs,
        placements=n_placements,
        magnetic_fields=1,
        subsystems=dict(sorted(sub_counts.items())),
    )


def convert_opal_to_db(
    fz_path: str | Path,
    out_db: str | Path,
    *,
    tag: str | None = None,
    root_name: str = "OPAL",
    v143_fkls_passive: bool = True,
) -> ConversionSummary:
    """Load an OPAL ZEBRA FZ file (`.fxinit` or `.fzinit`) and write a canonical LEPacy SQLite DB."""
    stores = load_zebra_fz(fz_path)
    geom = decode_geant3_geometry(stores)
    eff_tag, year = _infer_tag_and_year(fz_path, tag)
    return convert_g3_geometry_to_db(
        geom,
        out_db,
        tag=eff_tag,
        year=year,
        source_info=str(fz_path),
        root_name=root_name,
        v143_fkls_passive=v143_fkls_passive,
    )
