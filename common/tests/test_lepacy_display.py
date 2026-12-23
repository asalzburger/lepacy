"""Self-contained unit tests for LEPacy Nodehammer display conversion and styles."""

from __future__ import annotations

import io
import json
import math
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
COMMON_PY = REPO_ROOT / "common" / "python"
if str(COMMON_PY) not in sys.path:
    sys.path.insert(0, str(COMMON_PY))

from lepacy_db import (
    BooleanOp,
    Epoch,
    LepacyDatabase,
    LogicalVolume,
    Material,
    Placement,
    Solid,
    Transform3D,
)
from lepacy_display import (
    EXPERIMENTS,
    convert_sqlite_to_nhb,
    convert_sqlite_to_semantic_json,
    find_style_config,
    read_db_experiment,
)
from lepacy_display.cli import main as cli_main


def _build_mini_db(db_path: Path) -> None:
    """Create a small valid LEPacy SQLite DB covering primitives, reflections, and booleans."""
    with LepacyDatabase.create(db_path) as db:
        ep = db.add_epoch(Epoch(experiment="delphi", tag="mini_test", description="Display unit test"))
        db.add_material(ep, Material(name="AIR", density_g_cm3=1.2e-3, state="gas"))
        db.add_material(ep, Material(name="Silicon", density_g_cm3=2.33, state="solid"))

        db.add_solid(ep, Solid(name="WORLD", shape_type="box", params={"dx": 1000.0, "dy": 1000.0, "dz": 1000.0}))
        db.add_solid(ep, Solid(name="TUBE", shape_type="tube", params={"rmin": 10.0, "rmax": 50.0, "dz": 100.0}))
        db.add_solid(
            ep,
            Solid(
                name="CONE",
                shape_type="cone",
                params={"dz": 50.0, "rmin1": 10.0, "rmax1": 20.0, "rmin2": 30.0, "rmax2": 40.0},
            ),
        )
        db.add_solid(
            ep,
            Solid(name="TRD", shape_type="trd", params={"dx1": 10.0, "dx2": 20.0, "dy1": 5.0, "dy2": 15.0, "dz": 30.0}),
        )
        db.add_solid(
            ep,
            Solid(
                name="PCON",
                shape_type="polycone",
                params={"phi_start": 0.0, "phi_delta": 2.0 * math.pi, "z": [-20.0, 20.0], "rmin": [5.0, 5.0], "rmax": [15.0, 25.0]},
            ),
        )
        db.add_solid(
            ep,
            Solid(
                name="PGON",
                shape_type="polyhedra",
                params={"num_sides": 8, "phi_start": 0.0, "phi_delta": 2.0 * math.pi, "z": [-10.0, 10.0], "rmin": [4.0, 4.0], "rmax": [12.0, 12.0]},
            ),
        )
        db.add_solid(
            ep,
            Solid(
                name="TRAP",
                shape_type="trap",
                params={"dz": 20.0, "theta": 0.0, "phi": 0.0, "h1": 10.0, "bl1": 5.0, "tl1": 8.0, "alpha1": 0.0, "h2": 12.0, "bl2": 6.0, "tl2": 9.0, "alpha2": 0.0},
            ),
        )
        db.add_solid(ep, Solid(name="BOOL_SUB", shape_type="boolean", params={}))
        db.add_boolean_op(
            ep,
            BooleanOp(
                solid_name="BOOL_SUB",
                op="subtraction",
                left_solid_name="TUBE",
                right_solid_name="TRD",
                transform=Transform3D(tx=10.0, ty=0.0, tz=0.0),
            ),
        )
        db.add_solid(ep, Solid(name="ASSY", shape_type="assembly", params={}))

        db.add_logical_volume(
            ep, LogicalVolume(name="DELF", subsystem="DELF", solid_name="WORLD", material_name="AIR")
        )
        db.add_logical_volume(
            ep, LogicalVolume(name="VD_ASSY", subsystem="VD01", solid_name="ASSY", material_name=None)
        )
        db.add_logical_volume(
            ep,
            LogicalVolume(
                name="VD_CONE",
                subsystem="VD01",
                solid_name="CONE",
                material_name="Silicon",
                is_sensitive=True,
                sensitive_type="tracker",
            ),
        )
        db.add_logical_volume(
            ep, LogicalVolume(name="HPC_PCON", subsystem="HPC1", solid_name="PCON", material_name="Silicon")
        )
        db.add_logical_volume(
            ep, LogicalVolume(name="HAB_PGON", subsystem="HAB1", solid_name="PGON", material_name="Silicon")
        )
        db.add_logical_volume(
            ep, LogicalVolume(name="EMF_TRAP", subsystem="EMF1", solid_name="TRAP", material_name="Silicon")
        )
        db.add_logical_volume(
            ep, LogicalVolume(name="BEA_BOOL", subsystem="BEA1", solid_name="BOOL_SUB", material_name="Silicon")
        )

        # Root placement
        db.add_placement(ep, Placement(parent_vol_name=None, child_vol_name="DELF", name="DELF", copy_no=1))
        db.add_placement(ep, Placement(parent_vol_name="DELF", child_vol_name="VD_ASSY", name="VD_ASSY", copy_no=1))
        # Reflected cone placement: diag(1, 1, -1) has det = -1 and must swap r1/r2
        db.add_placement(
            ep,
            Placement(
                parent_vol_name="VD_ASSY",
                child_vol_name="VD_CONE",
                name="VD_CONE",
                copy_no=1,
                transform=Transform3D(tz=-200.0, r22=-1.0),
            ),
        )
        db.add_placement(ep, Placement(parent_vol_name="DELF", child_vol_name="HPC_PCON", name="HPC", copy_no=1))
        db.add_placement(ep, Placement(parent_vol_name="DELF", child_vol_name="HAB_PGON", name="HAB", copy_no=1))
        db.add_placement(ep, Placement(parent_vol_name="DELF", child_vol_name="EMF_TRAP", name="EMF", copy_no=1))
        db.add_placement(ep, Placement(parent_vol_name="DELF", child_vol_name="BEA_BOOL", name="BEA", copy_no=1))


class TestLepacyDisplay(unittest.TestCase):
    def test_convert_sqlite_to_semantic_json_shapes_and_reflections(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "mini.sqlite"
            _build_mini_db(db_path)

            exp, tag = read_db_experiment(db_path)
            self.assertEqual(exp, "delphi")
            self.assertEqual(tag, "mini_test")

            scene = convert_sqlite_to_semantic_json(db_path)
            self.assertEqual(scene["header"], {"type": "semantic", "version": 1})
            content = scene["content"]
            self.assertEqual(len(content["nodes"]), 7)

            # Verify reflected cone swapped (rMin1, rMax1) <-> (rMin2, rMax2) and converted mm -> cm
            nodes_by_name = {n["name"]: n for n in content["nodes"]}
            vd_cone = nodes_by_name["VD_CONE"]
            self.assertEqual(vd_cone["tags"]["subsystem"], "VD01")
            self.assertEqual(vd_cone["tags"]["subsystem_family"], "VD")
            self.assertEqual(vd_cone["tags"]["sensitive"], "true")
            self.assertEqual(vd_cone["tags"]["sensitive_type"], "tracker")
            self.assertEqual(vd_cone["locTrl"], [0.0, 0.0, -20.0])
            # Factored proper rotation for diag(1,1,-1) is identity -> omitted
            self.assertNotIn("locRot", vd_cone)

            lvols = {lv["id"]: lv for lv in content["logVols"]}
            shapes = {sh["id"]: sh for sh in content["shapes"]}
            cone_shape = shapes[lvols[vd_cone["logVolId"]]["shapeId"]]
            self.assertEqual(cone_shape["type"], "cone")
            self.assertAlmostEqual(cone_shape["rMin1"], 3.0)
            self.assertAlmostEqual(cone_shape["rMax1"], 4.0)
            self.assertAlmostEqual(cone_shape["rMin2"], 1.0)
            self.assertAlmostEqual(cone_shape["rMax2"], 2.0)

            shape_types = {sh["type"] for sh in content["shapes"]}
            self.assertTrue({"box", "tube", "cone", "trd", "pcon", "pgon", "generic_trap", "subtraction"} <= shape_types)

            # Verify JSON export via CLI
            out_json = Path(tmp) / "scene.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["convert", str(db_path), "-o", str(out_json)])
            self.assertEqual(rc, 0)
            self.assertTrue(out_json.is_file())
            loaded = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded["content"]["nodes"]), 7)

            # Direct API JSON export
            out_json2 = Path(tmp) / "scene2.json"
            n_nodes = convert_sqlite_to_nhb(db_path, out_json2)
            self.assertEqual(n_nodes, 7)

    def test_experiment_style_configs_exist_and_parse(self) -> None:
        for exp in EXPERIMENTS:
            style_path = find_style_config(exp)
            self.assertTrue(style_path.is_file(), f"Missing style config for {exp}: {style_path}")
            self.assertEqual(style_path.name, f"{exp}.toml")

            with style_path.open("rb") as fh:
                cfg = tomllib.load(fh)

            self.assertIn("materials", cfg)
            self.assertGreaterEqual(len(cfg["materials"]), 5)
            self.assertIn("selection_rules", cfg)
            self.assertGreaterEqual(len(cfg["selection_rules"]), 2)
            self.assertIn("rules", cfg)
            self.assertGreaterEqual(len(cfg["rules"]), 5)
            self.assertIn("defaults", cfg)

            # CLI style command resolves the exact same path
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["style", exp])
            self.assertEqual(rc, 0)
            self.assertEqual(Path(buf.getvalue().strip()).resolve(), style_path.resolve())


if __name__ == "__main__":
    unittest.main()
