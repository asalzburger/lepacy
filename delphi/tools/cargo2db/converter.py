"""Convert parsed DELPHI CARGO records into a canonical LEPacy SQLite database."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from lepacy_db.database import LepacyDatabase
from lepacy_db.models import (
    Epoch,
    LogicalVolume,
    MagneticField,
    Material,
    MaterialComponent,
    Placement,
    SensingDevice,
    Solid,
    Transform3D,
)

from .cargo_parser import CargoDatabase, CargoRecord, parse_cargo_files
from .shapes import build_comg_solids, lower_primitive_shape
from .transforms import (
    CM_TO_MM,
    compose_transforms,
    invert_transform,
    is_identity_transform,
    mtrx_to_transform3d,
    refr_to_transform3d,
)

ASSEMBLY_SOLID_NAME = "DELPHI_assembly"
DEFAULT_MATERIAL_NAME = "AIR*"


@dataclass
class ConversionStats:
    materials_written: int = 0
    solids_written: int = 0
    booleans_written: int = 0
    logical_volumes_written: int = 0
    placements_written: int = 0
    shared_repl_placements: int = 0
    unresolved_repls: list[tuple[str, list[str]]] = field(default_factory=list)
    missing_materials: set[str] = field(default_factory=set)
    synthesized_parents: list[str] = field(default_factory=list)
    sensing_devices_written: int = 0
    calb_skipped: int = 0
    vp_skipped: int = 0


def _subsystem_from_path(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    if not parts:
        return "DELF"
    top = parts[0].rstrip("*")
    return top if top else parts[0]


def _canonical_name_from_path(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    return "__".join(parts) if parts else "DELF"


def _parent_path(path: str) -> str | None:
    parts = [p for p in path.split("/") if p]
    if not parts:
        return None
    if len(parts) == 1:
        return None if parts[0] == "DELF" else "/DELF"
    return "/" + "/".join(parts[:-1])


def _leaf_name(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    return parts[-1] if parts else "DELF"


def _infer_material_state(name: str, density: float, comment: str) -> str:
    if density <= 1e-10:
        return "vacuum"
    upper = f"{name} {comment}".upper()
    if any(k in upper for k in ("LIQUID", "C6F14", "C5F12", "C4F10", "FREON", "LIQ ")):
        return "liquid"
    if density < 0.02:
        return "gas"
    return "solid"


def _extract_record_transform(rec: CargoRecord) -> Transform3D | None:
    mtrx = rec.get_floats("MTRX")
    if mtrx is not None and len(mtrx) >= 12:
        return mtrx_to_transform3d(mtrx)
    refr = rec.get_floats("REFR")
    if refr is not None and len(refr) >= 6:
        return refr_to_transform3d(refr)
    return None


def _classify_delphi_sensitivity(
    subsystem: str,
    path: str,
    material_name: str | None,
    has_children: bool,
) -> tuple[bool, str | None]:
    """Identify active sensitive DELPHI volumes and their DD4hep SD type ('tracker' | 'calorimeter')."""
    if not material_name:
        return False, None
    sub = subsystem.upper()
    mat = material_name.upper()
    leaf = _leaf_name(path).upper()
    depth = len([p for p in path.split("/") if p])

    # Trackers & Particle ID / Timing / Muon chambers -> SimTrackerHitCollection
    if sub == "VD" and mat == "SI**":
        return True, "tracker"
    if sub == "ID" and leaf == "GASV" and mat in ("IDCO", "ARM5"):
        return True, "tracker"
    if sub == "TPC" and mat == "ARM2":
        return True, "tracker"
    if sub == "OD" and mat == "ODA2":
        return True, "tracker"
    if sub in ("FCA1", "FCA2") and mat == "GASM":
        return True, "tracker"
    if sub in ("FCB1", "FCB2") and mat == "FBPA":
        return True, "tracker"
    if sub == "RIB" and not has_children and mat in ("FREG", "LFRE"):
        return True, "tracker"
    if sub in ("RIF1", "RIF2") and not has_children and mat in ("DFGA", "FREG", "LFRE"):
        return True, "tracker"
    if sub == "TOF" and mat == "SCIN":
        return True, "tracker"
    if sub == "HOF2" and mat == "SCIN":
        return True, "tracker"
    if sub in ("MUB1", "MUB2", "MUB3") and mat == "MBGM":
        return True, "tracker"
    if sub in ("MUF1", "MUF2", "MUF3", "MUF4") and mat == "MFGM":
        return True, "tracker"
    if sub == "MUS" and mat == "TUBE":
        return True, "tracker"

    # Calorimeters -> SimCalorimeterHitCollection
    if sub == "HPC" and ((mat == "HPAV" and depth == 2) or mat == "SCTL"):
        return True, "calorimeter"
    if sub in ("EMF1", "EMF2") and not has_children and mat == "EMAV":
        return True, "calorimeter"
    if sub == "HAB" and mat == "TUBE":
        return True, "calorimeter"
    if sub in ("HAF3", "HAF4") and mat == "TUBE":
        return True, "calorimeter"
    if sub == "STC" and not has_children and mat in ("HOAV", "SI**"):
        return True, "calorimeter"
    if sub in ("LUM1", "LUM2", "LUM3", "LUM4") and mat == "LSI*":
        return True, "calorimeter"
    if sub in ("TAG1", "TAG2") and mat == "SCIN":
        return True, "calorimeter"

    return False, None


def _extract_own_material(rec: CargoRecord) -> str | None:
    mats = rec.get_tokens("MATS")
    if mats:
        cand = mats[0].strip()
        if cand and cand != "****":
            # Per ddapp600.car DSTARS: 4-char Hollerith material names with
            # trailing spaces are right-padded with '*' (e.g. 'FE  ' -> 'FE**').
            if len(cand) < 4:
                cand = cand.ljust(4, "*")
            return cand
    return None


def _resolve_repl_target(
    path: str,
    repl_toks: list[str],
    detg: dict[str, CargoRecord],
    by_leaf: dict[str, list[str]],
) -> str | None:
    """Resolve DELPHI `*REPL` target path matching `ddapp600.car` `DSREPL`."""
    toks = [t.strip() for t in repl_toks if t.strip()]
    if not toks:
        return None

    if len(toks) > 1:
        cand = "/" + "/".join(toks)
        if cand in detg:
            return cand
        # Sometimes long REPL starts with DELF/
        if toks[0] == "DELF" and len(toks) > 2:
            cand2 = "/" + "/".join(toks[1:])
            if cand2 in detg:
                return cand2
        return None

    leaf = toks[0]
    # 1. Short replication: sibling under the same parent
    par = _parent_path(path)
    if par is None or par == "/DELF":
        sib = "/" + leaf
    else:
        sib = par + "/" + leaf
    if sib in detg and sib != path:
        return sib

    # 2. Top-level module match
    top_cand = "/" + leaf
    if top_cand in detg and top_cand != path:
        return top_cand

    # 3. Legacy DSREPL DFS: same leading detector character
    parts = [p for p in path.split("/") if p]
    cpat = parts[0][0] if parts else ""
    matches = [p for p in by_leaf.get(leaf, []) if p != path]
    same_det = [p for p in matches if p.lstrip("/").startswith(cpat)]
    if same_det:
        return same_det[0]
    if matches:
        return matches[0]
    return None


@dataclass
class _ResolvedNode:
    path: str
    lvol_name: str
    solid_name: str
    material_name: str | None
    is_assembly: bool
    frame_offset: Transform3D
    own_transform: Transform3D
    shared_with: str | None = None  # non-None when reusing template LogicalVolume


def convert_cargo_to_db(
    asc_paths: Iterable[Path | str],
    out_db_path: Path | str,
    *,
    tag: str = "va0u_98a",
    description: str = "DELPHI detector geometry converted from CARGO ASCII",
    vp: str | None = None,
    subsystems: set[str] | None = None,
    overwrite: bool = True,
) -> ConversionStats:
    """Parse DELPHI CARGO ASCII file(s) and write a canonical LEPacy SQLite DB."""
    cdb = parse_cargo_files(asc_paths, vp=vp)
    return write_cargo_database(
        cdb,
        out_db_path,
        tag=tag,
        description=description,
        vp=vp,
        subsystems=subsystems,
        overwrite=overwrite,
    )


def write_cargo_database(
    cdb: CargoDatabase,
    out_db_path: Path | str,
    *,
    tag: str = "va0u_98a",
    description: str = "DELPHI detector geometry converted from CARGO ASCII",
    vp: str | None = None,
    subsystems: set[str] | None = None,
    overwrite: bool = True,
) -> ConversionStats:
    """Write an already-parsed `CargoDatabase` into a canonical LEPacy SQLite DB."""
    stats = ConversionStats(calb_skipped=cdb.calb_skipped, vp_skipped=cdb.vp_skipped)

    # Optionally filter DETG to selected subsystems (always keeping /DELF and REPL targets)
    detg_all = cdb.detg
    if subsystems:
        norm_subs = {s.upper().rstrip("*") for s in subsystems}
        kept_paths: set[str] = set()
        for p in detg_all:
            if p == "/DELF" or _subsystem_from_path(p).upper() in norm_subs:
                kept_paths.add(p)
        # Transitively keep REPL targets & ancestors so filtered DB stays self-contained
        by_leaf_all: dict[str, list[str]] = defaultdict(list)
        for p in sorted(detg_all):
            by_leaf_all[_leaf_name(p)].append(p)
        queue = list(kept_paths)
        while queue:
            cur = queue.pop()
            par = _parent_path(cur)
            if par and par in detg_all and par not in kept_paths:
                kept_paths.add(par)
                queue.append(par)
            rec = detg_all.get(cur)
            if rec is not None:
                repl_toks = rec.get_tokens("REPL")
                if repl_toks:
                    tgt = _resolve_repl_target(cur, repl_toks, detg_all, by_leaf_all)
                    if tgt and tgt not in kept_paths:
                        kept_paths.add(tgt)
                        queue.append(tgt)
                        # Also pull template's subtree
                        pref = tgt.rstrip("/") + "/"
                        for subp in detg_all:
                            if subp.startswith(pref) and subp not in kept_paths:
                                kept_paths.add(subp)
                                queue.append(subp)
        detg = {p: detg_all[p] for p in kept_paths}
    else:
        detg = dict(detg_all)

    # Ensure /DELF root exists
    if "/DELF" not in detg:
        detg["/DELF"] = CargoRecord(
            section="GEOM",
            path="/DELF",
            fields={"SHAP": ["DUMY"]},
        )

    # Ensure every non-root node has its parent present (synthesize assembly if missing)
    for p in list(detg.keys()):
        cur = _parent_path(p)
        while cur is not None and cur not in detg:
            detg[cur] = CargoRecord(section="GEOM", path=cur, fields={"SHAP": ["DUMY"]})
            stats.synthesized_parents.append(cur)
            cur = _parent_path(cur)

    # Build indices
    by_leaf: dict[str, list[str]] = defaultdict(list)
    explicit_children: dict[str, list[str]] = defaultdict(list)
    for p in sorted(detg.keys()):
        by_leaf[_leaf_name(p)].append(p)
        par = _parent_path(p)
        if par is not None:
            explicit_children[par].append(p)

    # Create SQLite DB
    db = LepacyDatabase.create(
        out_db_path,
        overwrite=overwrite,
        metadata={
            "converter": "delphi.tools.cargo2db",
            "source_files": ",".join(Path(f).name for f in cdb.source_files),
        },
    )

    try:
        # Determine validity span from records
        valid_dates = [r.valid_from for r in detg.values() if r.valid_from]
        epoch_valid_from = min(valid_dates) if valid_dates else None
        epoch = Epoch(
            experiment="delphi",
            tag=tag,
            description=description,
            valid_from=vp or epoch_valid_from,
            source_info=", ".join(Path(f).name for f in cdb.source_files),
        )
        epoch_id = db.add_epoch(epoch)

        # 1. Write materials (*MATC)
        known_materials: set[str] = set()
        for mpath in sorted(cdb.materials.keys()):
            mrec = cdb.materials[mpath]
            mname = mpath.lstrip("/")
            matf = mrec.get_floats("MATF")
            if matf is None or len(matf) < 4:
                continue
            density = max(0.0, matf[1])
            z_eff = matf[2] if matf[2] > 0.0 else None
            a_eff = matf[3] if matf[3] > 0.0 else None
            radlen_mm = matf[4] * CM_TO_MM if len(matf) > 4 and matf[4] > 0.0 else None
            intlen_mm = matf[5] * CM_TO_MM if len(matf) > 5 and matf[5] > 0.0 else None
            comment = mrec.get_text("COMM") or ""
            state = _infer_material_state(mname, density, comment)

            # Optional CONS / FRAC mixture support
            components: list[MaterialComponent] = []
            cons = mrec.get_tokens("CONS")
            frac = mrec.get_floats("FRAC")
            if cons and frac and len(cons) == len(frac):
                for cname, fval in zip(cons, frac):
                    components.append(
                        MaterialComponent(
                            component_type="material",
                            component_name=cname.strip(),
                            fraction=abs(fval),
                            frac_type="mass" if fval > 0 else "atom",
                        )
                    )

            src_meta: dict[str, Any] = {"cargo_path": mpath, "matf_flag": int(round(matf[0]))}
            if mrec.valid_from:
                src_meta["valid_from"] = mrec.valid_from
            if comment:
                src_meta["comment"] = comment

            db.add_material(
                epoch_id,
                Material(
                    name=mname,
                    density_g_cm3=density,
                    state=state,
                    z_eff=z_eff,
                    a_eff=a_eff,
                    radlen_mm=radlen_mm,
                    intlen_mm=intlen_mm,
                    is_mixture=bool(components),
                    components=components,
                    source=src_meta,
                ),
            )
            known_materials.add(mname)
            stats.materials_written += 1

        # Guarantee fallback AIR* material exists if fixtures omit it
        if DEFAULT_MATERIAL_NAME not in known_materials:
            db.add_material(
                epoch_id,
                Material(
                    name=DEFAULT_MATERIAL_NAME,
                    density_g_cm3=0.00129,
                    state="gas",
                    z_eff=7.2,
                    a_eff=14.4,
                    radlen_mm=300500.0,
                    source={"synthesized": True},
                ),
            )
            known_materials.add(DEFAULT_MATERIAL_NAME)
            stats.materials_written += 1

        def ensure_material(mname: str | None) -> str:
            if not mname or mname == "****":
                return DEFAULT_MATERIAL_NAME
            if mname not in known_materials:
                stats.missing_materials.add(mname)
                db.add_material(
                    epoch_id,
                    Material(
                        name=mname,
                        density_g_cm3=0.00129,
                        state="unknown",
                        source={"synthesized_missing": True},
                    ),
                )
                known_materials.add(mname)
                stats.materials_written += 1
            return mname

        # Shared assembly solid for DUMY nodes
        db.add_solid(
            epoch_id,
            Solid(name=ASSEMBLY_SOLID_NAME, shape_type="assembly", params={}, source_shape="DUMY"),
        )
        stats.solids_written += 1

        # 2. Resolve & emit Solids and LogicalVolumes (handling *REPL templates first)
        resolved: dict[str, _ResolvedNode] = {}
        resolving: set[str] = set()
        used_lvol_names: set[str] = set()
        used_solid_names: set[str] = {ASSEMBLY_SOLID_NAME}
        # Track direct child placements emitted for each LogicalVolume so material-override
        # replicants can clone their template's child placements cleanly.
        lvol_child_placements: dict[str, list[tuple[str, str, Transform3D, str | None]]] = defaultdict(list)

        def alloc_name(base: str, used: set[str]) -> str:
            if base not in used:
                used.add(base)
                return base
            k = 2
            while f"{base}_{k}" in used:
                k += 1
            out = f"{base}_{k}"
            used.add(out)
            return out

        def emit_own_shape(path: str, rec: CargoRecord) -> tuple[str, bool, Transform3D]:
            """Emit solid(s) for `rec`; return `(solid_name, is_assembly, frame_offset)`."""
            comg_raw = rec.get_text("COMG")
            has_extra_sha = any(f"SHA{i}" in rec.fields for i in range(1, 10))
            shap_toks = rec.get_tokens("SHAP")

            if comg_raw is not None or has_extra_sha:
                shape_map: dict[int, list[str]] = {}
                if shap_toks and shap_toks[0].upper() not in ("NULL", "DUMY"):
                    shape_map[0] = shap_toks
                for idx in range(1, 10):
                    st = rec.get_tokens(f"SHA{idx}")
                    if st and st[0].upper() not in ("NULL", "DUMY"):
                        shape_map[idx] = st
                ref_map: dict[int, Transform3D] = {}
                for idx in range(1, 10):
                    rf = rec.get_floats(f"REF{idx}")
                    if rf is not None and len(rf) >= 6:
                        ref_map[idx] = refr_to_transform3d(rf)

                expr = comg_raw if comg_raw is not None else "+".join(str(k) for k in sorted(shape_map))
                base_sname = alloc_name(_canonical_name_from_path(path), used_solid_names)
                res = build_comg_solids(base_sname, expr, shape_map, ref_map)
                for sol in res.solids:
                    used_solid_names.add(sol.name)
                    db.add_solid(epoch_id, sol)
                    stats.solids_written += 1
                for bop in res.boolean_ops:
                    db.add_boolean_op(epoch_id, bop)
                    stats.booleans_written += 1
                return res.root_solid_name, False, res.frame_offset

            if not shap_toks or shap_toks[0].upper() in ("DUMY", "NULL"):
                return ASSEMBLY_SOLID_NAME, True, Transform3D.identity()

            sname = alloc_name(_canonical_name_from_path(path), used_solid_names)
            sol = lower_primitive_shape(sname, shap_toks)
            db.add_solid(epoch_id, sol)
            stats.solids_written += 1
            return sname, (sol.shape_type == "assembly"), Transform3D.identity()

        def resolve_node(path: str) -> _ResolvedNode:
            if path in resolved:
                return resolved[path]
            if path in resolving:
                raise RuntimeError(f"Cyclic *REPL reference involving '{path}'")
            resolving.add(path)

            rec = detg[path]
            par_path = _parent_path(path)
            par_node = resolve_node(par_path) if par_path is not None else None

            own_mat = _extract_own_material(rec)
            own_t = _extract_record_transform(rec)
            repl_toks = rec.get_tokens("REPL")
            has_own_children = bool(explicit_children.get(path))

            if repl_toks:
                tgt_path = _resolve_repl_target(path, repl_toks, detg, by_leaf)
                if tgt_path is not None and tgt_path not in resolving:
                    tpl = resolve_node(tgt_path)
                    eff_t = own_t if own_t is not None else tpl.own_transform
                    eff_mat = (
                        None
                        if tpl.is_assembly and own_mat is None
                        else (ensure_material(own_mat) if own_mat is not None else tpl.material_name)
                    )
                    if not tpl.is_assembly and eff_mat is None:
                        eff_mat = ensure_material(par_node.material_name if par_node else None)

                    # Share template LogicalVolume whenever no own children & material matches
                    if not has_own_children and eff_mat == tpl.material_name:
                        node = _ResolvedNode(
                            path=path,
                            lvol_name=tpl.lvol_name,
                            solid_name=tpl.solid_name,
                            material_name=tpl.material_name,
                            is_assembly=tpl.is_assembly,
                            frame_offset=tpl.frame_offset,
                            own_transform=eff_t,
                            shared_with=tpl.lvol_name,
                        )
                        resolved[path] = node
                        resolving.remove(path)
                        return node

                    # Distinct LogicalVolume reusing template's solid (material override or own children)
                    lv_name = alloc_name(_canonical_name_from_path(path), used_lvol_names)
                    sub = _subsystem_from_path(path)
                    final_mat = None if tpl.is_assembly else eff_mat
                    is_sens, sens_type = _classify_delphi_sensitivity(sub, path, final_mat, has_own_children)
                    src_info: dict[str, Any] = {"repl_target": tgt_path}
                    if rec.valid_from:
                        src_info["valid_from"] = rec.valid_from
                    db.add_logical_volume(
                        epoch_id,
                        LogicalVolume(
                            name=lv_name,
                            subsystem=sub,
                            solid_name=tpl.solid_name,
                            material_name=final_mat,
                            is_sensitive=is_sens,
                            sensitive_type=sens_type,
                            source_path=path,
                            source=src_info,
                        ),
                    )
                    stats.logical_volumes_written += 1
                    node = _ResolvedNode(
                        path=path,
                        lvol_name=lv_name,
                        solid_name=tpl.solid_name,
                        material_name=None if tpl.is_assembly else eff_mat,
                        is_assembly=tpl.is_assembly,
                        frame_offset=tpl.frame_offset,
                        own_transform=eff_t,
                        shared_with=None,
                    )
                    resolved[path] = node
                    resolving.remove(path)
                    return node
                else:
                    stats.unresolved_repls.append((path, repl_toks))

            # Non-REPL (or unresolved REPL fallback): build own solid & LogicalVolume
            sname, is_asm, frame_offset = emit_own_shape(path, rec)
            if is_asm:
                mat_name = None
            elif own_mat is not None:
                mat_name = ensure_material(own_mat)
            elif par_node is not None and par_node.material_name is not None:
                mat_name = par_node.material_name
            else:
                mat_name = ensure_material(DEFAULT_MATERIAL_NAME)

            lv_name = alloc_name(_canonical_name_from_path(path), used_lvol_names)
            sub = _subsystem_from_path(path)
            is_sens, sens_type = _classify_delphi_sensitivity(sub, path, mat_name, has_own_children)
            src_meta2: dict[str, Any] = {}
            if rec.valid_from:
                src_meta2["valid_from"] = rec.valid_from
            if rec.get_text("COMM"):
                src_meta2["comment"] = rec.get_text("COMM")
            if rec.get_floats("USER"):
                src_meta2["user"] = rec.get_floats("USER")

            db.add_logical_volume(
                epoch_id,
                LogicalVolume(
                    name=lv_name,
                    subsystem=sub,
                    solid_name=sname,
                    material_name=mat_name,
                    is_sensitive=is_sens,
                    sensitive_type=sens_type,
                    source_path=path,
                    source=src_meta2 or None,
                ),
            )
            stats.logical_volumes_written += 1
            node = _ResolvedNode(
                path=path,
                lvol_name=lv_name,
                solid_name=sname,
                material_name=mat_name,
                is_assembly=is_asm,
                frame_offset=frame_offset,
                own_transform=own_t if own_t is not None else Transform3D.identity(),
            )
            resolved[path] = node
            resolving.remove(path)
            return node

        # Resolve all DETG nodes sorted by (depth, path)
        ordered_paths = sorted(detg.keys(), key=lambda p: (p.count("/"), p))
        for p in ordered_paths:
            resolve_node(p)

        # 3. Emit Placements
        copy_counters: dict[tuple[str | None, str], int] = defaultdict(int)
        for p in ordered_paths:
            node = resolved[p]
            par_path = _parent_path(p)
            par_node = resolved[par_path] if par_path is not None else None
            par_lvol = par_node.lvol_name if par_node is not None else None

            # Effective transform accounting for parent & child COMG frame offsets:
            # T_eff = inv(parent.frame_offset) @ node.own_transform @ node.frame_offset
            t_eff = node.own_transform
            if not is_identity_transform(node.frame_offset):
                t_eff = compose_transforms(t_eff, node.frame_offset)
            if par_node is not None and not is_identity_transform(par_node.frame_offset):
                t_eff = compose_transforms(invert_transform(par_node.frame_offset), t_eff)

            key = (par_lvol, node.lvol_name)
            copy_no = copy_counters[key]
            copy_counters[key] += 1

            pname = _leaf_name(p)
            db.add_placement(
                epoch_id,
                Placement(
                    parent_vol_name=par_lvol,
                    child_vol_name=node.lvol_name,
                    name=pname,
                    copy_no=copy_no,
                    transform=t_eff,
                    only_flag="ONLY",
                    mode="both",
                    source_path=p,
                    source={"shared_template": node.shared_with} if node.shared_with else None,
                ),
            )
            stats.placements_written += 1
            if node.shared_with:
                stats.shared_repl_placements += 1
            if par_lvol is not None:
                lvol_child_placements[par_lvol].append((node.lvol_name, pname, t_eff, p))

        # 3b. For distinct LogicalVolumes created from *REPL with a material override and
        #     no explicit own children, clone the template's direct child placements so
        #     the replicated subtree is preserved.
        for p in ordered_paths:
            node = resolved[p]
            if node.shared_with is not None or explicit_children.get(p):
                continue
            rec = detg[p]
            repl_toks = rec.get_tokens("REPL")
            if not repl_toks:
                continue
            tgt_path = _resolve_repl_target(p, repl_toks, detg, by_leaf)
            if tgt_path is None or tgt_path not in resolved:
                continue
            tpl_lvol = resolved[tgt_path].lvol_name
            for child_lv, child_pname, child_t, child_src in lvol_child_placements.get(tpl_lvol, []):
                key = (node.lvol_name, child_lv)
                cno = copy_counters[key]
                copy_counters[key] += 1
                db.add_placement(
                    epoch_id,
                    Placement(
                        parent_vol_name=node.lvol_name,
                        child_vol_name=child_lv,
                        name=child_pname,
                        copy_no=cno,
                        transform=child_t,
                        only_flag="ONLY",
                        mode="both",
                        source_path=f"{p}/{child_pname}",
                        source={"cloned_from_repl_child": child_src},
                    ),
                )
                stats.placements_written += 1

        # 4. Write Sensing Devices (SDVG)
        for spath in sorted(cdb.sdvg.keys()):
            srec = cdb.sdvg[spath]
            parent_p, dev_name = srec.sdvg_parent_and_name
            if subsystems and parent_p not in resolved:
                continue
            parent_lvol = resolved[parent_p].lvol_name if parent_p in resolved else None
            fix5 = srec.get_floats("FIX5") or []
            sizc = srec.get_floats("SIZC") or []
            locc = srec.get_floats("LOCC") or []

            n_channels = int(round(fix5[0])) if fix5 else (len(locc) // 6 if locc else None)
            cells: list[dict[str, float]] = []
            for i in range(0, len(locc) - 5, 6):
                cells.append(
                    {
                        "x_mm": locc[i] * CM_TO_MM,
                        "y_mm": locc[i + 1] * CM_TO_MM,
                        "z_mm": locc[i + 2] * CM_TO_MM,
                        "theta_deg": locc[i + 3],
                        "phi_deg": locc[i + 4],
                        "cell_type": locc[i + 5],
                    }
                )
            s_params: dict[str, Any] = {
                "fix5": fix5,
                "cell_size_mm": [v * CM_TO_MM for v in sizc],
                "n_cells": len(cells),
                "cells": cells,
            }
            db.add_sensing_device(
                epoch_id,
                SensingDevice(
                    subdetector=_subsystem_from_path(parent_p),
                    device_type=dev_name,
                    logical_vol_name=parent_lvol,
                    n_channels=n_channels,
                    params=s_params,
                    source_path=spath,
                ),
            )
            stats.sensing_devices_written += 1

        # 5. Write DELPHI nominal solenoid magnetic field (1.23 T)
        db.add_magnetic_field(
            epoch_id,
            MagneticField(
                name="DELPHI_solenoid",
                field_type="solenoid_uniform",
                bx=0.0,
                by=0.0,
                bz=1.23,
                r_max_mm=2600.0,
                z_min_mm=-3700.0,
                z_max_mm=3700.0,
                params={"reference": "DELPHI NIM A303 (1991) 233", "nominal_bz_t": 1.23},
            ),
        )

        db.commit()
    finally:
        db.close()

    return stats
