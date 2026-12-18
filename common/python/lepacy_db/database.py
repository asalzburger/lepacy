"""SQLite writer, reader, summary, and deterministic JSON exporter for LEPacy."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import (
    SCHEMA_VERSION,
    Alignment,
    BooleanOp,
    Element,
    Epoch,
    LogicalVolume,
    MagneticField,
    Material,
    Placement,
    SensingDevice,
    Solid,
    TrackingMedium,
)

DEFAULT_SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "lepacy_db.sql"


def _dumps(obj: Any | None) -> str | None:
    if obj is None:
        return None
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class LepacyDatabase:
    """High-level interface to a LEPacy canonical SQLite geometry database."""

    def __init__(self, conn: sqlite3.Connection, path: Path | str = ":memory:") -> None:
        self.conn = conn
        self.path = Path(path) if path != ":memory:" else path
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")

    @classmethod
    def create(
        cls,
        path: Path | str = ":memory:",
        *,
        overwrite: bool = False,
        schema_path: Path = DEFAULT_SCHEMA_PATH,
        metadata: dict[str, str] | None = None,
    ) -> "LepacyDatabase":
        if path != ":memory:":
            p = Path(path)
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                if overwrite:
                    p.unlink()
                else:
                    raise FileExistsError(f"Database already exists: {p}")
        conn = sqlite3.connect(str(path))
        db = cls(conn, path)
        ddl = schema_path.read_text(encoding="utf-8")
        db.conn.executescript(ddl)
        db.conn.execute("PRAGMA foreign_keys = ON;")
        db.set_metadata("schema_version", SCHEMA_VERSION)
        db.set_metadata("created_at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        if metadata:
            for k, v in metadata.items():
                db.set_metadata(k, v)
        db.conn.commit()
        return db

    @classmethod
    def open(cls, path: Path | str, *, read_only: bool = False) -> "LepacyDatabase":
        if read_only and path != ":memory:":
            uri = f"file:{Path(path).resolve()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True)
        else:
            conn = sqlite3.connect(str(path))
        return cls(conn, path)

    def __enter__(self) -> "LepacyDatabase":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is None:
            try:
                self.conn.commit()
            except sqlite3.OperationalError:
                pass
        else:
            self.conn.rollback()
        self.close()

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------
    # Metadata & Epochs
    # ------------------------------------------------------------------
    def set_metadata(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO metadata (key, value) VALUES (?, ?)",
            (key, str(value)),
        )

    def get_metadata(self) -> dict[str, str]:
        rows = self.conn.execute("SELECT key, value FROM metadata ORDER BY key").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def add_epoch(self, epoch: Epoch) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO epochs (
                experiment, tag, description, valid_from, valid_to,
                run_min, run_max, setup_codes_json, source_info
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch.experiment,
                epoch.tag,
                epoch.description,
                epoch.valid_from,
                epoch.valid_to,
                epoch.run_min,
                epoch.run_max,
                _dumps(epoch.setup_codes),
                epoch.source_info,
            ),
        )
        epoch.id = int(cur.lastrowid)
        return epoch.id

    def get_epoch_id(self, tag: str, experiment: str | None = None) -> int:
        if experiment is not None:
            row = self.conn.execute(
                "SELECT id FROM epochs WHERE tag = ? AND experiment = ?",
                (tag, experiment),
            ).fetchone()
        else:
            rows = self.conn.execute("SELECT id FROM epochs WHERE tag = ?", (tag,)).fetchall()
            if len(rows) > 1:
                raise ValueError(f"Multiple epochs share tag '{tag}'; specify experiment")
            row = rows[0] if rows else None
        if row is None:
            raise KeyError(f"Epoch not found: tag={tag!r}, experiment={experiment!r}")
        return int(row["id"])

    # ------------------------------------------------------------------
    # Elements, Materials, Tracking Media
    # ------------------------------------------------------------------
    def add_element(self, element: Element) -> int:
        cur = self.conn.execute(
            "INSERT OR REPLACE INTO elements (symbol, name, z, a) VALUES (?, ?, ?, ?)",
            (element.symbol, element.name, element.z, element.a),
        )
        element.id = int(cur.lastrowid)
        return element.id

    def add_material(self, epoch_id: int, material: Material) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO materials (
                epoch_id, name, density_g_cm3, state, z_eff, a_eff,
                radlen_mm, intlen_mm, is_mixture, source_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                material.name,
                material.density_g_cm3,
                material.state,
                material.z_eff,
                material.a_eff,
                material.radlen_mm,
                material.intlen_mm,
                1 if (material.is_mixture or material.components) else 0,
                _dumps(material.source),
            ),
        )
        mat_id = int(cur.lastrowid)
        material.id = mat_id
        for comp in material.components:
            self.conn.execute(
                """
                INSERT INTO material_components (
                    material_id, component_type, component_name, fraction, frac_type
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (mat_id, comp.component_type, comp.component_name, comp.fraction, comp.frac_type),
            )
        return mat_id

    def _lookup_id(self, table: str, epoch_id: int, name: str) -> int:
        row = self.conn.execute(
            f"SELECT id FROM {table} WHERE epoch_id = ? AND name = ?",
            (epoch_id, name),
        ).fetchone()
        if row is None:
            raise KeyError(f"{table} entry not found in epoch {epoch_id}: {name!r}")
        return int(row["id"])

    def add_tracking_medium(self, epoch_id: int, medium: TrackingMedium) -> int:
        mat_id = self._lookup_id("materials", epoch_id, medium.material_name)
        cur = self.conn.execute(
            """
            INSERT INTO tracking_media (
                epoch_id, name, material_id, is_sensitive, field_flag, field_max_t,
                tmaxfd_deg, stemax_mm, deemax, epsil_mm, stmin_mm, params_json, source_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                medium.name,
                mat_id,
                1 if medium.is_sensitive else 0,
                medium.field_flag,
                medium.field_max_t,
                medium.tmaxfd_deg,
                medium.stemax_mm,
                medium.deemax,
                medium.epsil_mm,
                medium.stmin_mm,
                _dumps(medium.params),
                _dumps(medium.source),
            ),
        )
        medium.id = int(cur.lastrowid)
        return medium.id

    # ------------------------------------------------------------------
    # Solids & Booleans
    # ------------------------------------------------------------------
    def add_solid(self, epoch_id: int, solid: Solid) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO solids (epoch_id, name, shape_type, params_json, source_shape, source_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                solid.name,
                solid.shape_type,
                _dumps(solid.params) or "{}",
                solid.source_shape,
                _dumps(solid.source),
            ),
        )
        solid.id = int(cur.lastrowid)
        return solid.id

    def add_boolean_op(self, epoch_id: int, bop: BooleanOp) -> None:
        solid_id = self._lookup_id("solids", epoch_id, bop.solid_name)
        left_id = self._lookup_id("solids", epoch_id, bop.left_solid_name)
        right_id = self._lookup_id("solids", epoch_id, bop.right_solid_name)
        self.conn.execute(
            """
            INSERT INTO boolean_ops (
                solid_id, op, left_solid_id, right_solid_id,
                tx, ty, tz, r00, r01, r02, r10, r11, r12, r20, r21, r22
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (solid_id, bop.op, left_id, right_id, *bop.transform.as_sql_tuple()),
        )

    # ------------------------------------------------------------------
    # Logical Volumes & Placements
    # ------------------------------------------------------------------
    def add_logical_volume(self, epoch_id: int, lvol: LogicalVolume) -> int:
        solid_id = self._lookup_id("solids", epoch_id, lvol.solid_name)
        mat_id = (
            self._lookup_id("materials", epoch_id, lvol.material_name)
            if lvol.material_name is not None
            else None
        )
        med_id = (
            self._lookup_id("tracking_media", epoch_id, lvol.medium_name)
            if lvol.medium_name is not None
            else None
        )
        cur = self.conn.execute(
            """
            INSERT INTO logical_volumes (
                epoch_id, name, subsystem, solid_id, material_id, medium_id,
                is_sensitive, sensitive_type, vis_attrs_json, division_json,
                source_path, source_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                lvol.name,
                lvol.subsystem,
                solid_id,
                mat_id,
                med_id,
                1 if lvol.is_sensitive else 0,
                lvol.sensitive_type,
                _dumps(lvol.vis_attrs),
                _dumps(lvol.division),
                lvol.source_path,
                _dumps(lvol.source),
            ),
        )
        lvol.id = int(cur.lastrowid)
        return lvol.id

    def add_placement(self, epoch_id: int, placement: Placement) -> int:
        parent_id = (
            self._lookup_id("logical_volumes", epoch_id, placement.parent_vol_name)
            if placement.parent_vol_name is not None
            else None
        )
        child_id = self._lookup_id("logical_volumes", epoch_id, placement.child_vol_name)
        cur = self.conn.execute(
            """
            INSERT INTO placements (
                epoch_id, parent_vol_id, child_vol_id, name, copy_no,
                tx, ty, tz, r00, r01, r02, r10, r11, r12, r20, r21, r22,
                only_flag, mode, source_path, source_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                parent_id,
                child_id,
                placement.name,
                placement.copy_no,
                *placement.transform.as_sql_tuple(),
                placement.only_flag,
                placement.mode,
                placement.source_path,
                _dumps(placement.source),
            ),
        )
        placement.id = int(cur.lastrowid)
        return placement.id

    # ------------------------------------------------------------------
    # Alignments, Sensing Devices, Magnetic Fields
    # ------------------------------------------------------------------
    def add_alignment(self, epoch_id: int, alignment: Alignment) -> int:
        t = alignment.transform
        cur = self.conn.execute(
            """
            INSERT INTO alignments (
                epoch_id, volume_path, dx, dy, dz,
                r00, r01, r02, r10, r11, r12, r20, r21, r22,
                valid_from, valid_to, run_min, run_max, source_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                alignment.volume_path,
                *t.as_sql_tuple(),
                alignment.valid_from,
                alignment.valid_to,
                alignment.run_min,
                alignment.run_max,
                _dumps(alignment.source),
            ),
        )
        alignment.id = int(cur.lastrowid)
        return alignment.id

    def add_sensing_device(self, epoch_id: int, sdev: SensingDevice) -> int:
        lvol_id = (
            self._lookup_id("logical_volumes", epoch_id, sdev.logical_vol_name)
            if sdev.logical_vol_name is not None
            else None
        )
        cur = self.conn.execute(
            """
            INSERT INTO sensing_devices (
                epoch_id, logical_vol_id, subdetector, device_type,
                n_channels, params_json, source_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                lvol_id,
                sdev.subdetector,
                sdev.device_type,
                sdev.n_channels,
                _dumps(sdev.params) or "{}",
                sdev.source_path,
            ),
        )
        sdev.id = int(cur.lastrowid)
        return sdev.id

    def add_magnetic_field(self, epoch_id: int, field: MagneticField) -> int:
        cur = self.conn.execute(
            """
            INSERT INTO magnetic_fields (
                epoch_id, name, field_type, bx, by, bz,
                r_max_mm, z_min_mm, z_max_mm, map_uri, params_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                epoch_id,
                field.name,
                field.field_type,
                field.bx,
                field.by,
                field.bz,
                field.r_max_mm,
                field.z_min_mm,
                field.z_max_mm,
                field.map_uri,
                _dumps(field.params),
            ),
        )
        field.id = int(cur.lastrowid)
        return field.id

    # ------------------------------------------------------------------
    # Inspection & Deterministic JSON Export
    # ------------------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        """Return compact counts per epoch and table for quick inspection."""
        meta = self.get_metadata()
        epochs = []
        for row in self.conn.execute("SELECT * FROM epochs ORDER BY experiment, tag").fetchall():
            eid = row["id"]
            shapes = {
                r["shape_type"]: r["cnt"]
                for r in self.conn.execute(
                    "SELECT shape_type, COUNT(*) AS cnt FROM solids WHERE epoch_id = ? "
                    "GROUP BY shape_type ORDER BY cnt DESC, shape_type",
                    (eid,),
                ).fetchall()
            }
            subsystems = {
                r["subsystem"]: r["cnt"]
                for r in self.conn.execute(
                    "SELECT subsystem, COUNT(*) AS cnt FROM logical_volumes WHERE epoch_id = ? "
                    "GROUP BY subsystem ORDER BY subsystem",
                    (eid,),
                ).fetchall()
            }
            epochs.append(
                {
                    "experiment": row["experiment"],
                    "tag": row["tag"],
                    "valid_from": row["valid_from"],
                    "valid_to": row["valid_to"],
                    "run_min": row["run_min"],
                    "run_max": row["run_max"],
                    "materials": self._count("materials", eid),
                    "tracking_media": self._count("tracking_media", eid),
                    "solids": self._count("solids", eid),
                    "boolean_ops": self.conn.execute(
                        "SELECT COUNT(*) FROM boolean_ops b JOIN solids s ON b.solid_id = s.id WHERE s.epoch_id = ?",
                        (eid,),
                    ).fetchone()[0],
                    "logical_volumes": self._count("logical_volumes", eid),
                    "placements": self._count("placements", eid),
                    "alignments": self._count("alignments", eid),
                    "sensing_devices": self._count("sensing_devices", eid),
                    "magnetic_fields": self._count("magnetic_fields", eid),
                    "shapes": shapes,
                    "subsystems": subsystems,
                }
            )
        return {
            "metadata": meta,
            "elements": self.conn.execute("SELECT COUNT(*) FROM elements").fetchone()[0],
            "epochs": epochs,
        }

    def _count(self, table: str, epoch_id: int) -> int:
        return int(
            self.conn.execute(f"SELECT COUNT(*) FROM {table} WHERE epoch_id = ?", (epoch_id,)).fetchone()[0]
        )

    def dump_epoch_dict(
        self,
        tag: str,
        *,
        experiment: str | None = None,
        subsystem: str | None = None,
        mode: str = "clean",
    ) -> dict[str, Any]:
        """Export one epoch (optionally filtered by subsystem and placement mode) as a deterministic dict."""
        if mode not in ("raw", "clean"):
            raise ValueError(f"mode must be 'raw' or 'clean', got {mode!r}")
        eid = self.get_epoch_id(tag, experiment=experiment)
        ep = dict(self.conn.execute("SELECT * FROM epochs WHERE id = ?", (eid,)).fetchone())
        if ep["setup_codes_json"]:
            ep["setup_codes"] = json.loads(ep["setup_codes_json"])
        ep.pop("setup_codes_json", None)

        lvol_query = (
            "SELECT lv.*, s.name AS solid_name, m.name AS material_name, tm.name AS medium_name "
            "FROM logical_volumes lv "
            "JOIN solids s ON lv.solid_id = s.id "
            "LEFT JOIN materials m ON lv.material_id = m.id "
            "LEFT JOIN tracking_media tm ON lv.medium_id = tm.id "
            "WHERE lv.epoch_id = ?"
        )
        lvol_params: list[Any] = [eid]
        if subsystem is not None:
            lvol_query += " AND lv.subsystem = ?"
            lvol_params.append(subsystem)
        lvol_query += " ORDER BY lv.name"
        lvol_rows = self.conn.execute(lvol_query, lvol_params).fetchall()
        lvol_ids = {r["id"] for r in lvol_rows}

        # Collect solids referenced by selected logical volumes (plus recursive boolean operands)
        needed_solid_ids: set[int] = {r["solid_id"] for r in lvol_rows}
        if subsystem is None:
            for r in self.conn.execute("SELECT id FROM solids WHERE epoch_id = ?", (eid,)).fetchall():
                needed_solid_ids.add(r["id"])
        else:
            queue = list(needed_solid_ids)
            while queue:
                sid = queue.pop()
                bop = self.conn.execute(
                    "SELECT left_solid_id, right_solid_id FROM boolean_ops WHERE solid_id = ?",
                    (sid,),
                ).fetchone()
                if bop:
                    for cid in (bop["left_solid_id"], bop["right_solid_id"]):
                        if cid not in needed_solid_ids:
                            needed_solid_ids.add(cid)
                            queue.append(cid)

        solids_out = []
        solid_id_to_name: dict[int, str] = {}
        for r in self.conn.execute(
            "SELECT * FROM solids WHERE epoch_id = ? ORDER BY name", (eid,)
        ).fetchall():
            solid_id_to_name[r["id"]] = r["name"]
            if r["id"] in needed_solid_ids:
                solids_out.append(
                    {
                        "name": r["name"],
                        "shape_type": r["shape_type"],
                        "params": json.loads(r["params_json"]),
                        "source_shape": r["source_shape"],
                    }
                )

        booleans_out = []
        for r in self.conn.execute(
            """
            SELECT b.*, s.name AS solid_name
            FROM boolean_ops b JOIN solids s ON b.solid_id = s.id
            WHERE s.epoch_id = ? ORDER BY s.name
            """,
            (eid,),
        ).fetchall():
            if r["solid_id"] in needed_solid_ids:
                booleans_out.append(
                    {
                        "solid": r["solid_name"],
                        "op": r["op"],
                        "left": solid_id_to_name[r["left_solid_id"]],
                        "right": solid_id_to_name[r["right_solid_id"]],
                        "translation_mm": [r["tx"], r["ty"], r["tz"]],
                        "rotation": [
                            [r["r00"], r["r01"], r["r02"]],
                            [r["r10"], r["r11"], r["r12"]],
                            [r["r20"], r["r21"], r["r22"]],
                        ],
                    }
                )

        # Materials
        mats_out = []
        for r in self.conn.execute(
            "SELECT * FROM materials WHERE epoch_id = ? ORDER BY name", (eid,)
        ).fetchall():
            comps = [
                {
                    "component_type": c["component_type"],
                    "component_name": c["component_name"],
                    "fraction": c["fraction"],
                    "frac_type": c["frac_type"],
                }
                for c in self.conn.execute(
                    "SELECT * FROM material_components WHERE material_id = ? ORDER BY id",
                    (r["id"],),
                ).fetchall()
            ]
            mats_out.append(
                {
                    "name": r["name"],
                    "density_g_cm3": r["density_g_cm3"],
                    "state": r["state"],
                    "z_eff": r["z_eff"],
                    "a_eff": r["a_eff"],
                    "radlen_mm": r["radlen_mm"],
                    "intlen_mm": r["intlen_mm"],
                    "is_mixture": bool(r["is_mixture"]),
                    "components": comps,
                }
            )

        # Placements matching mode ('both' or requested mode)
        lvol_id_to_name = {
            r["id"]: r["name"]
            for r in self.conn.execute(
                "SELECT id, name FROM logical_volumes WHERE epoch_id = ?", (eid,)
            ).fetchall()
        }
        placements_out = []
        for r in self.conn.execute(
            """
            SELECT * FROM placements
            WHERE epoch_id = ? AND mode IN ('both', ?)
            ORDER BY COALESCE(parent_vol_id, -1), name, copy_no
            """,
            (eid, mode),
        ).fetchall():
            if subsystem is not None and r["child_vol_id"] not in lvol_ids:
                continue
            placements_out.append(
                {
                    "name": r["name"],
                    "parent": lvol_id_to_name[r["parent_vol_id"]] if r["parent_vol_id"] is not None else None,
                    "child": lvol_id_to_name[r["child_vol_id"]],
                    "copy_no": r["copy_no"],
                    "translation_mm": [r["tx"], r["ty"], r["tz"]],
                    "rotation": [
                        [r["r00"], r["r01"], r["r02"]],
                        [r["r10"], r["r11"], r["r12"]],
                        [r["r20"], r["r21"], r["r22"]],
                    ],
                    "only_flag": r["only_flag"],
                    "mode": r["mode"],
                }
            )

        lvols_out = [
            {
                "name": r["name"],
                "subsystem": r["subsystem"],
                "solid": r["solid_name"],
                "material": r["material_name"],
                "medium": r["medium_name"],
                "is_sensitive": bool(r["is_sensitive"]),
                "sensitive_type": r["sensitive_type"],
                "source_path": r["source_path"],
            }
            for r in lvol_rows
        ]

        fields_out = [
            {
                "name": r["name"],
                "field_type": r["field_type"],
                "b_t": [r["bx"], r["by"], r["bz"]],
                "r_max_mm": r["r_max_mm"],
                "z_min_mm": r["z_min_mm"],
                "z_max_mm": r["z_max_mm"],
                "map_uri": r["map_uri"],
            }
            for r in self.conn.execute(
                "SELECT * FROM magnetic_fields WHERE epoch_id = ? ORDER BY name", (eid,)
            ).fetchall()
        ]

        return {
            "metadata": self.get_metadata(),
            "epoch": ep,
            "mode": mode,
            "materials": mats_out,
            "solids": solids_out,
            "boolean_ops": booleans_out,
            "logical_volumes": lvols_out,
            "placements": placements_out,
            "magnetic_fields": fields_out,
        }
