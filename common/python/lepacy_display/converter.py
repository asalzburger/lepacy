"""Convert LEPacy canonical SQLite detector databases into Nodehammer scenes and projects.

Preserves exact rigid transforms (factoring det(R) = -1 reflections into Z-reflected
solids so all output transforms are proper rotations, matching LepacyGeometryBuilder),
converts lengths from mm to nodehammer's canonical cm, and attaches LEPacy metadata
(experiment, epoch, subsystem, subsystem_family, material_state, sensitive,
sensitive_type, shape_type, copy_no) as nodehammer tags on every node.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from typing import Any

MM_TO_CM = 0.1
EXPERIMENTS = ("aleph", "delphi", "l3", "opal")


def _repo_root_candidates() -> list[Path]:
    """Return candidate LEPacy root directories (source tree and installed prefix)."""
    candidates: list[Path] = []
    for env_var in ("LEPACY_SOURCE_DIR", "LEPACY_COMPACT_DIR", "LEPACY_ROOT"):
        val = os.environ.get(env_var)
        if val:
            candidates.append(Path(val))
    here = Path(__file__).resolve()
    # Source tree: <repo>/common/python/lepacy_display/converter.py -> parents[3] == <repo>
    if len(here.parents) > 3:
        candidates.append(here.parents[3])
    # Installed tree: <prefix>/share/LEPacy/python/lepacy_display/converter.py -> parents[2] == <prefix>/share/LEPacy
    if len(here.parents) > 2:
        candidates.append(here.parents[2])
    return candidates


def find_nodehammer(explicit: Path | None = None) -> Path:
    """Locate the ``nodehammer`` CLI executable."""
    if explicit is not None:
        if explicit.is_file():
            return explicit
        raise FileNotFoundError(f"nodehammer executable not found at {explicit}")

    env_bin = os.environ.get("NODEHAMMER_BIN")
    if env_bin:
        p = Path(env_bin)
        if p.is_file():
            return p

    on_path = shutil.which("nodehammer")
    if on_path:
        return Path(on_path)

    rel_paths = (
        Path("extern/nodehammer/build/RelWithDebInfo/nodehammer"),
        Path("extern/nodehammer/build/Release/nodehammer"),
        Path("extern/nodehammer/build/Debug/nodehammer"),
        Path("extern/nodehammer/build/nodehammer"),
        Path("bin/nodehammer"),
    )
    for root in _repo_root_candidates():
        for rel in rel_paths:
            cand = root / rel
            if cand.is_file():
                return cand

    raise FileNotFoundError(
        "Could not locate the 'nodehammer' executable. Build extern/nodehammer "
        "(see common/display/README.md), add it to PATH, set NODEHAMMER_BIN, "
        "or pass --nodehammer /path/to/nodehammer."
    )


def find_style_config(experiment: str, style_name: str | None = None) -> Path:
    """Resolve the default Nodehammer TOML style configuration for an experiment."""
    exp = experiment.strip().lower()
    fname = style_name if style_name else f"{exp}.toml"
    if not fname.endswith(".toml"):
        fname = f"{fname}.toml"

    exp_env = os.environ.get(f"LEPACY_{exp.upper()}_DISPLAY_STYLE")
    if style_name is None and exp_env:
        p = Path(exp_env)
        if p.is_file():
            return p

    exp_dir_env = os.environ.get("LEPACY_EXPERIMENTS_DIR")
    if exp_dir_env:
        cand = Path(exp_dir_env) / exp / "display" / fname
        if cand.is_file():
            return cand

    for root in _repo_root_candidates():
        for rel in (
            Path("experiments") / exp / "display" / fname,
            Path("share/LEPacy/experiments") / exp / "display" / fname,
        ):
            cand = root / rel
            if cand.is_file():
                return cand

    raise FileNotFoundError(
        f"Could not locate Nodehammer style '{fname}' for experiment '{exp}'."
    )


def read_db_experiment(db_path: Path) -> tuple[str, str]:
    """Return ``(experiment, epoch_tag)`` from a single-epoch LEPacy SQLite DB."""
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    try:
        epochs = con.execute("SELECT experiment, tag FROM epochs").fetchall()
    finally:
        con.close()
    if len(epochs) != 1:
        raise RuntimeError(f"Expected 1 epoch in {db_path}, found {len(epochs)}")
    return str(epochs[0]["experiment"]), str(epochs[0]["tag"])


def subsystem_family(sub: str) -> str:
    f = sub
    while f and (f[-1].isdigit() or f[-1] == "*"):
        f = f[:-1]
    return f or sub


def mat_det(r: tuple[float, ...]) -> float:
    return (
        r[0] * (r[4] * r[8] - r[5] * r[7])
        - r[1] * (r[3] * r[8] - r[5] * r[6])
        + r[2] * (r[3] * r[7] - r[4] * r[6])
    )


def left_reflect_z(
    r: tuple[float, ...], t: tuple[float, float, float]
) -> tuple[tuple[float, ...], tuple[float, float, float]]:
    return (
        (r[0], r[1], r[2], r[3], r[4], r[5], -r[6], -r[7], -r[8]),
        (t[0], t[1], -t[2]),
    )


def factor_reflection(
    r: tuple[float, ...], t: tuple[float, float, float]
) -> tuple[tuple[float, ...], tuple[float, float, float], bool]:
    if mat_det(r) >= 0.0:
        return r, t, False
    # Right-multiply by diag(1, 1, -1): negate column 2 so det(R_proper) = +1.
    r_proper = (r[0], r[1], -r[2], r[3], r[4], -r[5], r[6], r[7], -r[8])
    return r_proper, t, True


def is_identity_rot(r: tuple[float, ...]) -> bool:
    ident = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    return all(abs(a - b) <= 1e-12 for a, b in zip(r, ident))


def rot_to_col_major(r: tuple[float, ...]) -> list[float]:
    # LEPacy stores row-major (r00,r01,r02, r10,r11,r12, r20,r21,r22).
    # nodehammer glm_json expects column-major (col0, col1, col2).
    return [r[0], r[3], r[6], r[1], r[4], r[7], r[2], r[5], r[8]]


def add_transform(
    obj: dict[str, Any],
    rot_key: str,
    trl_key: str,
    r: tuple[float, ...],
    t_mm: tuple[float, float, float],
) -> None:
    if not is_identity_rot(r):
        obj[rot_key] = rot_to_col_major(r)
    if any(abs(v) > 1e-12 for v in t_mm):
        obj[trl_key] = [t_mm[0] * MM_TO_CM, t_mm[1] * MM_TO_CM, t_mm[2] * MM_TO_CM]


def trap_to_generic_trap(p: dict[str, Any], reflect_z: bool) -> dict[str, Any]:
    """Convert G4Trap/TGeoTrap parameters (mm, rad) to nodehammer generic_trap (cm)."""
    dz = max(1e-3, float(p["dz"]))
    h1 = max(1e-3, float(p["h1"]))
    bl1 = max(1e-3, float(p["bl1"]))
    tl1 = max(1e-3, float(p["tl1"]))
    h2 = max(1e-3, float(p["h2"]))
    bl2 = max(1e-3, float(p["bl2"]))
    tl2 = max(1e-3, float(p["tl2"]))
    a1 = float(p.get("alpha1", 0.0))
    a2 = float(p.get("alpha2", 0.0))
    theta = float(p.get("theta", 0.0))
    phi = float(p.get("phi", 0.0))

    if abs(a1 - a2) > 0.0 and abs(a1 - a2) < 1e-3:
        am = 0.5 * (a1 + a2)
        a1 = a2 = am
    s1 = (tl1 - bl1) / h1
    s2 = (tl2 - bl2) / h2
    if abs(s1 - s2) > 1e-9 and abs(s1 - s2) < 1e-2:
        sm = 0.5 * (s1 + s2)
        m1 = 0.5 * (bl1 + tl1)
        m2 = 0.5 * (bl2 + tl2)
        bl1 = max(1e-3, m1 - 0.5 * sm * h1)
        tl1 = max(1e-3, m1 + 0.5 * sm * h1)
        bl2 = max(1e-3, m2 - 0.5 * sm * h2)
        tl2 = max(1e-3, m2 + 0.5 * sm * h2)

    if reflect_z:
        h1, h2 = h2, h1
        bl1, bl2 = bl2, bl1
        tl1, tl2 = tl2, tl1
        a1, a2 = a2, a1
        phi += math.pi

    tx = math.tan(theta) * math.cos(phi)
    ty = math.tan(theta) * math.sin(phi)
    ta1 = math.tan(a1)
    ta2 = math.tan(a2)

    cx1, cy1 = -dz * tx, -dz * ty
    cx2, cy2 = +dz * tx, +dz * ty

    verts_mm = [
        (cx1 - h1 * ta1 - bl1, cy1 - h1),
        (cx1 + h1 * ta1 - tl1, cy1 + h1),
        (cx1 + h1 * ta1 + tl1, cy1 + h1),
        (cx1 - h1 * ta1 + bl1, cy1 - h1),
        (cx2 - h2 * ta2 - bl2, cy2 - h2),
        (cx2 + h2 * ta2 - tl2, cy2 + h2),
        (cx2 + h2 * ta2 + tl2, cy2 + h2),
        (cx2 - h2 * ta2 + bl2, cy2 - h2),
    ]
    return {
        "type": "generic_trap",
        "dz": dz * MM_TO_CM,
        "vertices": [[x * MM_TO_CM, y * MM_TO_CM] for x, y in verts_mm],
    }


def convert_sqlite_to_semantic_json(db_path: Path) -> dict[str, Any]:
    """Build a Nodehammer semantic scene JSON dict from a LEPacy SQLite DB."""
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    epochs = cur.execute("SELECT id, experiment, tag, description FROM epochs").fetchall()
    if len(epochs) != 1:
        con.close()
        raise RuntimeError(f"Expected 1 epoch in {db_path}, found {len(epochs)}")
    epoch = epochs[0]
    experiment = str(epoch["experiment"])
    epoch_tag = str(epoch["tag"])

    # Load materials
    materials_out: list[dict[str, Any]] = []
    mat_id_map: dict[int, int] = {}
    mat_state_by_db_id: dict[int, str] = {}
    next_mat_id = 1
    for row in cur.execute(
        "SELECT id, name, density_g_cm3, state FROM materials ORDER BY id"
    ):
        db_mid = int(row["id"])
        mat_id_map[db_mid] = next_mat_id
        mat_state_by_db_id[db_mid] = str(row["state"] or "unknown")
        materials_out.append(
            {
                "id": next_mat_id,
                "name": str(row["name"]),
                "density": float(row["density_g_cm3"]),
            }
        )
        next_mat_id += 1

    # Synthetic material for assemblies with material_id IS NULL
    assembly_mat_id = next_mat_id
    materials_out.append({"id": assembly_mat_id, "name": "LEPacy_Assembly", "density": 0.0})

    # Load solids & booleans
    solids_db: dict[int, sqlite3.Row] = {
        int(r["id"]): r
        for r in cur.execute("SELECT id, name, shape_type, params_json FROM solids")
    }
    bools_db: dict[int, sqlite3.Row] = {
        int(r["solid_id"]): r for r in cur.execute("SELECT * FROM boolean_ops")
    }

    shapes_out: list[dict[str, Any]] = []
    shape_cache: dict[tuple[int, bool], int] = {}
    next_shape_id = 1

    def get_shape_id(db_sid: int, reflect_z: bool) -> int:
        rec = solids_db[db_sid]
        stype = str(rec["shape_type"])
        z_sym = stype in ("box", "tube", "assembly")
        eff_refl = reflect_z and not z_sym
        key = (db_sid, eff_refl)
        if key in shape_cache:
            return shape_cache[key]

        nonlocal next_shape_id
        if stype == "boolean":
            bop = bools_db[db_sid]
            r = tuple(
                float(bop[k])
                for k in ("r00", "r01", "r02", "r10", "r11", "r12", "r20", "r21", "r22")
            )
            t = (float(bop["tx"]), float(bop["ty"]), float(bop["tz"]))
            if reflect_z:
                r, t = left_reflect_z(r, t)
            r_prop, t_prop, right_refl = factor_reflection(r, t)
            left_id = get_shape_id(int(bop["left_solid_id"]), reflect_z)
            right_id = get_shape_id(int(bop["right_solid_id"]), right_refl)
            sid = next_shape_id
            next_shape_id += 1
            entry: dict[str, Any] = {
                "id": sid,
                "type": str(bop["op"]),
                "left": left_id,
                "right": right_id,
            }
            add_transform(entry, "rightRot", "rightTrl", r_prop, t_prop)
            shapes_out.append(entry)
            shape_cache[key] = sid
            return sid

        p = json.loads(rec["params_json"]) if rec["params_json"] else {}
        entry = {}
        if stype == "assembly":
            entry = {"type": "box", "dx": 0.001, "dy": 0.001, "dz": 0.001}
        elif stype == "box":
            entry = {
                "type": "box",
                "dx": float(p["dx"]) * MM_TO_CM,
                "dy": float(p["dy"]) * MM_TO_CM,
                "dz": float(p["dz"]) * MM_TO_CM,
            }
        elif stype == "tube":
            entry = {
                "type": "tube",
                "rMin": float(p.get("rmin", 0.0)) * MM_TO_CM,
                "rMax": float(p["rmax"]) * MM_TO_CM,
                "dz": float(p["dz"]) * MM_TO_CM,
                "phiStart": float(p.get("phi_start", 0.0)),
                "phiDelta": float(p.get("phi_delta", 2.0 * math.pi)),
            }
        elif stype == "cone":
            rmin1, rmax1 = float(p.get("rmin1", 0.0)), float(p["rmax1"])
            rmin2, rmax2 = float(p.get("rmin2", 0.0)), float(p["rmax2"])
            if eff_refl:
                rmin1, rmin2 = rmin2, rmin1
                rmax1, rmax2 = rmax2, rmax1
            entry = {
                "type": "cone",
                "rMin1": rmin1 * MM_TO_CM,
                "rMax1": rmax1 * MM_TO_CM,
                "rMin2": rmin2 * MM_TO_CM,
                "rMax2": rmax2 * MM_TO_CM,
                "dz": float(p["dz"]) * MM_TO_CM,
                "phiStart": float(p.get("phi_start", 0.0)),
                "phiDelta": float(p.get("phi_delta", 2.0 * math.pi)),
            }
        elif stype == "trd":
            dx1, dx2 = float(p["dx1"]), float(p["dx2"])
            dy1, dy2 = float(p["dy1"]), float(p["dy2"])
            if eff_refl:
                dx1, dx2 = dx2, dx1
                dy1, dy2 = dy2, dy1
            entry = {
                "type": "trd",
                "dx1": dx1 * MM_TO_CM,
                "dx2": dx2 * MM_TO_CM,
                "dy1": dy1 * MM_TO_CM,
                "dy2": dy2 * MM_TO_CM,
                "dz": float(p["dz"]) * MM_TO_CM,
            }
        elif stype in ("polycone", "polyhedra"):
            zs = [float(v) for v in p["z"]]
            rmins = [float(v) for v in p["rmin"]]
            rmaxs = [float(v) for v in p["rmax"]]
            if eff_refl:
                zs = [-v for v in reversed(zs)]
                rmins = list(reversed(rmins))
                rmaxs = list(reversed(rmaxs))
            sections = [
                {"z": z * MM_TO_CM, "rMin": r0 * MM_TO_CM, "rMax": r1 * MM_TO_CM}
                for z, r0, r1 in zip(zs, rmins, rmaxs)
            ]
            if stype == "polycone":
                entry = {
                    "type": "pcon",
                    "phiStart": float(p.get("phi_start", 0.0)),
                    "phiDelta": float(p.get("phi_delta", 2.0 * math.pi)),
                    "sections": sections,
                }
            else:
                entry = {
                    "type": "pgon",
                    "nSides": int(p["num_sides"]),
                    "phiStart": float(p.get("phi_start", 0.0)),
                    "phiDelta": float(p.get("phi_delta", 2.0 * math.pi)),
                    "sections": sections,
                }
        elif stype == "trap":
            entry = trap_to_generic_trap(p, eff_refl)
        elif stype == "arb8":
            dz = float(p["dz"]) * MM_TO_CM
            verts = p["vertices"]
            ordered = [verts[(i + 4) % 8] if eff_refl else verts[i] for i in range(8)]
            entry = {
                "type": "generic_trap",
                "dz": dz,
                "vertices": [[float(v[0]) * MM_TO_CM, float(v[1]) * MM_TO_CM] for v in ordered],
            }
        elif stype == "tessellated":
            jverts = p["vertices"]
            zsgn = -1.0 if eff_refl else 1.0
            verts_cm = [
                [float(v[0]) * MM_TO_CM, float(v[1]) * MM_TO_CM, zsgn * float(v[2]) * MM_TO_CM]
                for v in jverts
            ]
            tris = []
            for f in p["facets"]:
                n = len(f)
                for k in range(1, n - 1):
                    i0, i1, i2 = int(f[0]), int(f[k]), int(f[k + 1])
                    if eff_refl:
                        tris.append([verts_cm[i0], verts_cm[i2], verts_cm[i1]])
                    else:
                        tris.append([verts_cm[i0], verts_cm[i1], verts_cm[i2]])
            entry = {"type": "tessellated", "triangles": tris}
        else:
            entry = {"type": "unknown", "originalType": stype}

        sid = next_shape_id
        next_shape_id += 1
        entry["id"] = sid
        shapes_out.append(entry)
        shape_cache[key] = sid
        return sid

    # Load logical volumes
    lvols_db: dict[int, sqlite3.Row] = {
        int(r["id"]): r
        for r in cur.execute(
            """
            SELECT id, name, subsystem, solid_id, material_id, is_sensitive, sensitive_type
            FROM logical_volumes
            """
        )
    }

    # Load placements
    children_by_parent: dict[int, list[sqlite3.Row]] = {}
    root_placements: list[sqlite3.Row] = []
    for row in cur.execute(
        """
        SELECT id, parent_vol_id, child_vol_id, name, copy_no,
               tx, ty, tz, r00, r01, r02, r10, r11, r12, r20, r21, r22, mode
        FROM placements
        WHERE mode IN ('both', 'clean')
        ORDER BY id
        """
    ):
        if row["parent_vol_id"] is None:
            root_placements.append(row)
        else:
            children_by_parent.setdefault(int(row["parent_vol_id"]), []).append(row)

    if len(root_placements) != 1:
        con.close()
        raise RuntimeError(f"Expected 1 root placement in {db_path}, found {len(root_placements)}")

    logvols_out: list[dict[str, Any]] = []
    logvol_cache: dict[tuple[int, bool], int] = {}
    next_lvol_id = 1

    def get_lvol_id(db_vid: int, reflect_z: bool) -> int:
        key = (db_vid, reflect_z)
        if key in logvol_cache:
            return logvol_cache[key]
        nonlocal next_lvol_id
        vrec = lvols_db[db_vid]
        sid = get_shape_id(int(vrec["solid_id"]), reflect_z)
        mid = mat_id_map[int(vrec["material_id"])] if vrec["material_id"] is not None else assembly_mat_id
        lvid = next_lvol_id
        next_lvol_id += 1
        vname = str(vrec["name"]) + ("_rz" if reflect_z else "")
        logvols_out.append({"id": lvid, "name": vname, "shapeId": sid, "materialId": mid})
        logvol_cache[key] = lvid
        return lvid

    nodes_out: list[dict[str, Any]] = []
    next_node_id = 1

    def expand_node(
        db_vid: int,
        plc_name: str,
        copy_no: int,
        r_prop: tuple[float, ...],
        t_mm: tuple[float, float, float],
        reflect_z: bool,
        parent_node_id: int | None,
    ) -> int:
        nonlocal next_node_id
        nid = next_node_id
        next_node_id += 1

        vrec = lvols_db[db_vid]
        srec = solids_db[int(vrec["solid_id"])]
        lvid = get_lvol_id(db_vid, reflect_z)
        sub = str(vrec["subsystem"])
        mat_state = (
            mat_state_by_db_id[int(vrec["material_id"])]
            if vrec["material_id"] is not None
            else "vacuum"
        )

        tags: dict[str, str] = {
            "experiment": experiment,
            "epoch": epoch_tag,
            "subsystem": sub,
            "subsystem_family": subsystem_family(sub),
            "material_state": mat_state,
            "shape_type": str(srec["shape_type"]),
            "sensitive": "true" if int(vrec["is_sensitive"]) else "false",
            "copy_no": str(copy_no),
        }
        if vrec["sensitive_type"]:
            tags["sensitive_type"] = str(vrec["sensitive_type"])

        node_obj: dict[str, Any] = {
            "id": nid,
            "name": plc_name,
            "logVolId": lvid,
            "sourceSystem": "lepacy",
            "tags": tags,
        }
        if parent_node_id is not None:
            node_obj["parentId"] = parent_node_id
        add_transform(node_obj, "locRot", "locTrl", r_prop, t_mm)

        nodes_out.append(node_obj)

        child_ids: list[int] = []
        sibling_counts: dict[str, int] = {}
        for pl in children_by_parent.get(db_vid, []):
            cr = tuple(
                float(pl[k])
                for k in ("r00", "r01", "r02", "r10", "r11", "r12", "r20", "r21", "r22")
            )
            ct = (float(pl["tx"]), float(pl["ty"]), float(pl["tz"]))
            if reflect_z:
                cr, ct = left_reflect_z(cr, ct)
            cr_prop, ct_prop, c_refl = factor_reflection(cr, ct)
            base_name = str(pl["name"])
            cno = int(pl["copy_no"])
            idx = sibling_counts.get(base_name, 0)
            sibling_counts[base_name] = idx + 1
            cname = base_name if idx == 0 else f"{base_name}_{idx}"
            cid = expand_node(
                int(pl["child_vol_id"]),
                cname,
                cno,
                cr_prop,
                ct_prop,
                c_refl,
                nid,
            )
            child_ids.append(cid)

        if child_ids:
            node_obj["children"] = child_ids
        return nid

    rpl = root_placements[0]
    rr = tuple(
        float(rpl[k])
        for k in ("r00", "r01", "r02", "r10", "r11", "r12", "r20", "r21", "r22")
    )
    rt = (float(rpl["tx"]), float(rpl["ty"]), float(rpl["tz"]))
    rr_prop, rt_prop, root_refl = factor_reflection(rr, rt)
    root_id = expand_node(
        int(rpl["child_vol_id"]),
        str(rpl["name"]),
        int(rpl["copy_no"]),
        rr_prop,
        rt_prop,
        root_refl,
        None,
    )

    con.close()
    return {
        "header": {"type": "semantic", "version": 1},
        "content": {
            "rootId": root_id,
            "sourceFile": db_path.name,
            "nodes": nodes_out,
            "logVols": logvols_out,
            "shapes": shapes_out,
            "materials": materials_out,
        },
    }


def convert_sqlite_to_nhb(
    db_path: Path,
    output_path: Path,
    *,
    nodehammer: Path | None = None,
) -> int:
    """Convert a LEPacy SQLite DB to a Nodehammer ``.nhb.zst`` or semantic ``.json``."""
    scene = convert_sqlite_to_semantic_json(db_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    n_nodes = len(scene["content"]["nodes"])

    if output_path.suffix == ".json":
        with output_path.open("w", encoding="utf-8") as fh:
            json.dump(scene, fh, separators=(",", ":"))
        return n_nodes

    nh_bin = find_nodehammer(nodehammer)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
        json.dump(scene, tmp, separators=(",", ":"))
        tmp_path = Path(tmp.name)

    try:
        subprocess.run(
            [str(nh_bin), "convert", "-i", str(tmp_path), "-o", str(output_path)],
            check=True,
        )
    finally:
        if tmp_path.exists():
            os.unlink(tmp_path)
    return n_nodes


def pack_nhproj(
    db_path: Path,
    output_path: Path,
    *,
    style_config: Path | None = None,
    nodehammer: Path | None = None,
) -> Path:
    """Convert a LEPacy SQLite DB and pack a styled ``.nhproj`` archive."""
    nh_bin = find_nodehammer(nodehammer)
    if style_config is None:
        experiment, _ = read_db_experiment(db_path)
        style_config = find_style_config(experiment)
    elif not style_config.is_file():
        raise FileNotFoundError(f"Style config not found: {style_config}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lepacy_nh_") as tmpdir:
        tmp_root = Path(tmpdir)
        stem = db_path.stem
        nhb_path = tmp_root / f"{stem}.nhb.zst"
        staged_style = tmp_root / style_config.name
        shutil.copyfile(style_config, staged_style)
        convert_sqlite_to_nhb(db_path, nhb_path, nodehammer=nh_bin)
        subprocess.run(
            [
                str(nh_bin),
                "project",
                "pack",
                "-c",
                str(staged_style),
                "-i",
                str(nhb_path),
                "-o",
                str(output_path),
            ],
            check=True,
        )
    return output_path
