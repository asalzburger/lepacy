"""Integrity, schema, DAG, transform, and shape validator for LEPacy SQLite DBs."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field

from .database import LepacyDatabase
from .models import Transform3D
from .shapes import validate_shape_params


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _find_cycle(adj: dict[int, list[int]]) -> list[int] | None:
    """Detect a directed cycle using 3-color DFS; returns cycle node list or None."""
    state: dict[int, int] = {}  # 0=unvisited, 1=visiting, 2=done
    parent: dict[int, int | None] = {}

    for start in list(adj.keys()):
        if state.get(start, 0) != 0:
            continue
        stack: list[tuple[int, int]] = [(start, 0)]
        state[start] = 1
        parent[start] = None
        while stack:
            node, idx = stack[-1]
            nbrs = adj.get(node, [])
            if idx < len(nbrs):
                stack[-1] = (node, idx + 1)
                nxt = nbrs[idx]
                st = state.get(nxt, 0)
                if st == 1:
                    cycle = [nxt, node]
                    cur = parent.get(node)
                    while cur is not None and cur != nxt:
                        cycle.append(cur)
                        cur = parent.get(cur)
                    cycle.append(nxt)
                    cycle.reverse()
                    return cycle
                if st == 0:
                    state[nxt] = 1
                    parent[nxt] = node
                    stack.append((nxt, 0))
            else:
                state[node] = 2
                stack.pop()
    return None


def validate_database(db: LepacyDatabase, *, rot_tol: float = 1e-4) -> ValidationReport:
    """Run full structural, mathematical, and schema checks on a LEPacy SQLite DB."""
    report = ValidationReport()
    conn = db.conn

    # 1. SQLite integrity & foreign-key checks
    fk_rows = conn.execute("PRAGMA foreign_key_check;").fetchall()
    for r in fk_rows:
        report.errors.append(f"Foreign key violation in table '{r[0]}' rowid={r[1]} -> '{r[2]}'")

    integ = conn.execute("PRAGMA integrity_check;").fetchone()
    if integ is None or integ[0] != "ok":
        report.errors.append(f"SQLite integrity_check failed: {integ}")

    # 2. Metadata check
    meta = db.get_metadata()
    if "schema_version" not in meta:
        report.errors.append("Missing required metadata key 'schema_version'")

    # 3. Materials check
    for m in conn.execute("SELECT id, epoch_id, name, is_mixture, density_g_cm3 FROM materials").fetchall():
        if m["is_mixture"]:
            cnt = conn.execute(
                "SELECT COUNT(*) FROM material_components WHERE material_id = ?",
                (m["id"],),
            ).fetchone()[0]
            if cnt == 0:
                report.errors.append(
                    f"Epoch {m['epoch_id']}: mixture material '{m['name']}' has no material_components"
                )

    # 4. Solids & boolean DAG check
    solid_types: dict[int, str] = {}
    solid_names: dict[int, str] = {}
    solid_epochs: dict[int, int] = {}
    for s in conn.execute("SELECT id, epoch_id, name, shape_type, params_json FROM solids").fetchall():
        sid = int(s["id"])
        solid_types[sid] = s["shape_type"]
        solid_names[sid] = s["name"]
        solid_epochs[sid] = int(s["epoch_id"])
        try:
            params = json.loads(s["params_json"])
        except json.JSONDecodeError as exc:
            report.errors.append(f"Solid '{s['name']}': invalid JSON params ({exc})")
            continue
        for err in validate_shape_params(s["shape_type"], params):
            report.errors.append(f"Solid '{s['name']}': {err}")

    bool_adj: dict[int, list[int]] = defaultdict(list)
    bool_solids_seen: set[int] = set()
    for b in conn.execute("SELECT * FROM boolean_ops").fetchall():
        sid = int(b["solid_id"])
        lid = int(b["left_solid_id"])
        rid = int(b["right_solid_id"])
        bool_solids_seen.add(sid)
        if solid_types.get(sid) != "boolean":
            report.errors.append(
                f"boolean_ops row for solid '{solid_names.get(sid, sid)}' has shape_type='{solid_types.get(sid)}' (expected 'boolean')"
            )
        if solid_epochs.get(sid) != solid_epochs.get(lid) or solid_epochs.get(sid) != solid_epochs.get(rid):
            report.errors.append(f"boolean_ops for '{solid_names.get(sid, sid)}' references solid from another epoch")
        t = Transform3D(
            b["tx"], b["ty"], b["tz"],
            b["r00"], b["r01"], b["r02"],
            b["r10"], b["r11"], b["r12"],
            b["r20"], b["r21"], b["r22"],
        )
        if not t.is_orthogonal(tol=rot_tol):
            report.errors.append(
                f"boolean_ops for '{solid_names.get(sid, sid)}': non-orthogonal rotation (err={t.orthogonality_error():.2e})"
            )
        bool_adj[sid].extend([lid, rid])

    for sid, stype in solid_types.items():
        if stype == "boolean" and sid not in bool_solids_seen:
            report.errors.append(f"Boolean solid '{solid_names[sid]}' has no matching boolean_ops row")

    bcycle = _find_cycle(bool_adj)
    if bcycle is not None:
        names = " -> ".join(solid_names.get(n, str(n)) for n in bcycle)
        report.errors.append(f"Cycle detected in boolean_ops: {names}")

    # 5. Logical volumes: material presence & epoch consistency
    lvol_names: dict[int, str] = {}
    lvol_epochs: dict[int, int] = {}
    for lv in conn.execute(
        "SELECT id, epoch_id, name, solid_id, material_id FROM logical_volumes"
    ).fetchall():
        lid = int(lv["id"])
        lvol_names[lid] = lv["name"]
        lvol_epochs[lid] = int(lv["epoch_id"])
        stype = solid_types.get(int(lv["solid_id"]))
        if stype != "assembly" and lv["material_id"] is None:
            report.errors.append(
                f"LogicalVolume '{lv['name']}' (shape_type='{stype}') must specify a material_id"
            )
        if solid_epochs.get(int(lv["solid_id"])) != int(lv["epoch_id"]):
            report.errors.append(f"LogicalVolume '{lv['name']}' references solid from another epoch")

    # 6. Placements: orthogonality, epoch consistency, DAG acyclicity, root presence
    for ep in conn.execute("SELECT id, experiment, tag FROM epochs").fetchall():
        eid = int(ep["id"])
        for mode in ("raw", "clean"):
            adj: dict[int, list[int]] = defaultdict(list)
            rows = conn.execute(
                "SELECT * FROM placements WHERE epoch_id = ? AND mode IN ('both', ?)",
                (eid, mode),
            ).fetchall()
            if not rows:
                continue
            roots = 0
            for p in rows:
                pid = p["parent_vol_id"]
                cid = int(p["child_vol_id"])
                if lvol_epochs.get(cid) != eid:
                    report.errors.append(f"Placement '{p['name']}' references child volume from another epoch")
                if pid is None:
                    roots += 1
                else:
                    pid_i = int(pid)
                    if lvol_epochs.get(pid_i) != eid:
                        report.errors.append(f"Placement '{p['name']}' references parent volume from another epoch")
                    adj[pid_i].append(cid)
            if roots == 0:
                report.errors.append(
                    f"Epoch '{ep['experiment']}:{ep['tag']}' (mode={mode}) has placements but no root (parent_vol_id IS NULL)"
                )
            pcycle = _find_cycle(adj)
            if pcycle is not None:
                names = " -> ".join(lvol_names.get(n, str(n)) for n in pcycle)
                report.errors.append(
                    f"Cycle detected in placements for epoch '{ep['experiment']}:{ep['tag']}' (mode={mode}): {names}"
                )

    for p in conn.execute("SELECT * FROM placements").fetchall():
        t = Transform3D(
            p["tx"], p["ty"], p["tz"],
            p["r00"], p["r01"], p["r02"],
            p["r10"], p["r11"], p["r12"],
            p["r20"], p["r21"], p["r22"],
        )
        if not t.is_orthogonal(tol=rot_tol):
            report.errors.append(
                f"Placement '{p['name']}' (id={p['id']}): non-orthogonal rotation (err={t.orthogonality_error():.2e})"
            )

    # 7. Alignments orthogonality
    for a in conn.execute("SELECT * FROM alignments").fetchall():
        t = Transform3D(
            a["dx"], a["dy"], a["dz"],
            a["r00"], a["r01"], a["r02"],
            a["r10"], a["r11"], a["r12"],
            a["r20"], a["r21"], a["r22"],
        )
        if not t.is_orthogonal(tol=rot_tol):
            report.errors.append(
                f"Alignment '{a['volume_path']}' (id={a['id']}): non-orthogonal rotation (err={t.orthogonality_error():.2e})"
            )

    return report
