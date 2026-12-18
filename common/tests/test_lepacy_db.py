"""Unit tests for the LEPacy canonical SQLite schema, Python API, validator, and CLI."""

from __future__ import annotations

import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from lepacy_db import (
    CANONICAL_SHAPES,
    SCHEMA_VERSION,
    Alignment,
    BooleanOp,
    Element,
    Epoch,
    LepacyDatabase,
    LogicalVolume,
    MagneticField,
    Material,
    MaterialComponent,
    Placement,
    SensingDevice,
    Solid,
    TrackingMedium,
    Transform3D,
    validate_database,
    validate_shape_params,
)
from lepacy_db.cli import main as cli_main


def _populate_delphi_and_aleph(db: LepacyDatabase) -> tuple[int, int]:
    """Populate one DELPHI-style epoch and one ALEPH-style epoch in the same DB."""
    db.add_element(Element(symbol="Al", name="Aluminium", z=13.0, a=26.9815))
    db.add_element(Element(symbol="Si", name="Silicon", z=14.0, a=28.0855))

    # --- DELPHI epoch (CARGO / DDAPP style) ---
    d_eid = db.add_epoch(
        Epoch(
            experiment="delphi",
            tag="va0u",
            description="DELPHI LEP2 2000 baseline (synthetic subset)",
            valid_from="1994-10-01T00:00:00Z",
            valid_to="2000-11-02T23:59:59Z",
            source_info="cernsnap98a_nomlep.asc",
        )
    )
    db.add_material(
        d_eid,
        Material(name="AIR*", density_g_cm3=1.29e-3, state="gas", z_eff=7.2, a_eff=14.4, radlen_mm=300500.0),
    )
    db.add_material(
        d_eid,
        Material(name="AL**", density_g_cm3=2.7, state="solid", z_eff=13.0, a_eff=26.98, radlen_mm=89.0),
    )
    db.add_material(
        d_eid,
        Material(name="FE**", density_g_cm3=7.87, state="solid", z_eff=26.0, a_eff=55.85, radlen_mm=17.6),
    )

    db.add_solid(d_eid, Solid("DELF_env", "tube", {"rmin": 0.0, "rmax": 6000.0, "dz": 9000.0}, source_shape="CYL1"))
    db.add_solid(d_eid, Solid("BEA_asm", "assembly", {}, source_shape="DUMY"))
    db.add_solid(d_eid, Solid("TRA_main", "tube", {"rmin": 53.0, "rmax": 55.0, "dz": 594.0}, source_shape="CYL1"))
    db.add_solid(d_eid, Solid("TRA_flange", "tube", {"rmin": 53.0, "rmax": 73.0, "dz": 11.0}, source_shape="CYL1"))
    db.add_solid(d_eid, Solid("TRA_union", "boolean", {}, source_shape="COMG"))
    db.add_boolean_op(
        d_eid,
        BooleanOp(
            solid_name="TRA_union",
            op="union",
            left_solid_name="TRA_main",
            right_solid_name="TRA_flange",
            transform=Transform3D.translation(0.0, 0.0, 583.0),
        ),
    )

    db.add_logical_volume(d_eid, LogicalVolume("DELF", "DELF", "DELF_env", "AIR*", source_path="/DELF"))
    db.add_logical_volume(d_eid, LogicalVolume("BEA*", "BEA*", "BEA_asm", None, source_path="/BEA*"))
    db.add_logical_volume(d_eid, LogicalVolume("BEA_TRA", "BEA*", "TRA_union", "AL**", source_path="/BEA*/TRA2"))

    db.add_placement(d_eid, Placement(child_vol_name="DELF", name="DELF_root", parent_vol_name=None))
    db.add_placement(d_eid, Placement(child_vol_name="BEA*", name="BEA_in_DELF", parent_vol_name="DELF"))
    # Template reuse (*REPL): place BEA_TRA twice (raw + clean override example on copy 1)
    db.add_placement(
        d_eid,
        Placement(
            child_vol_name="BEA_TRA",
            name="TRA2",
            parent_vol_name="BEA*",
            copy_no=0,
            transform=Transform3D.translation(0.0, 0.0, 2146.0),
            mode="both",
        ),
    )
    db.add_placement(
        d_eid,
        Placement(
            child_vol_name="BEA_TRA",
            name="TRA1",
            parent_vol_name="BEA*",
            copy_no=1,
            transform=Transform3D.from_euler_zxz(0.0, math.pi, 0.0, translation=(0.0, 0.0, -2146.0)),
            mode="raw",
        ),
    )
    db.add_placement(
        d_eid,
        Placement(
            child_vol_name="BEA_TRA",
            name="TRA1",
            parent_vol_name="BEA*",
            copy_no=1,
            transform=Transform3D.from_euler_zxz(0.0, math.pi, 0.0, translation=(0.0, 0.0, -2146.1)),
            mode="clean",
        ),
    )
    db.add_alignment(d_eid, Alignment(volume_path="/DELF/BEA*/TRA2", transform=Transform3D.translation(0.1, -0.05, 0.0)))
    db.add_sensing_device(
        d_eid,
        SensingDevice(
            subdetector="TPC*",
            device_type="PAPL",
            n_channels=1680,
            params={"fix5": [1680, 1, 1, 0, 0]},
            source_path="/TPC*/SC02/PAPL",
        ),
    )
    db.add_magnetic_field(
        d_eid,
        MagneticField(
            name="DELPHI_solenoid",
            field_type="solenoid_uniform",
            bz=1.23,
            r_max_mm=2600.0,
            z_min_mm=-3700.0,
            z_max_mm=3700.0,
        ),
    )

    # --- ALEPH epoch (GEANT3 / ADBSCONS style) ---
    a_eid = db.add_epoch(
        Epoch(
            experiment="aleph",
            tag="adbs314_1998",
            description="ALEPH LEP2 1998 setup (synthetic subset)",
            run_min=45000,
            run_max=48999,
            setup_codes={"BP": 4, "VD": 8, "IT": 3, "TP": 4},
            source_info="adbs314.daf",
        )
    )
    db.add_material(a_eid, Material(name="AIR", density_g_cm3=1.205e-3, state="gas", z_eff=7.3, a_eff=14.61))
    db.add_material(
        a_eid,
        Material(
            name="SILICON_MIX",
            density_g_cm3=2.33,
            state="solid",
            is_mixture=True,
            components=[MaterialComponent("element", "Si", 1.0, "atom")],
        ),
    )
    db.add_tracking_medium(
        a_eid,
        TrackingMedium(
            name="AIF",
            material_name="AIR",
            is_sensitive=False,
            field_flag=3,
            field_max_t=1.5,
            tmaxfd_deg=60.0,
            epsil_mm=5.0,
            stmin_mm=10.0,
        ),
    )
    db.add_tracking_medium(
        a_eid,
        TrackingMedium(
            name="VD_SILICON",
            material_name="SILICON_MIX",
            is_sensitive=True,
            field_flag=3,
            field_max_t=1.5,
            params={"CUTGAM": 1e-4},
        ),
    )
    db.add_solid(a_eid, Solid("ALEF_tube", "tube", {"rmin": 0.0, "rmax": 5000.0, "dz": 6000.0}, source_shape="TUBE"))
    db.add_solid(
        a_eid,
        Solid(
            "ECEA_pcon",
            "polycone",
            {
                "phi_start": 0.0,
                "phi_delta": 2 * math.pi,
                "z": [2400.0, 3100.0],
                "rmin": [570.0, 570.0],
                "rmax": [2350.0, 2350.0],
            },
            source_shape="PCON",
        ),
    )
    db.add_logical_volume(a_eid, LogicalVolume("ALEF", "ALEF", "ALEF_tube", "AIR", medium_name="AIF"))
    db.add_logical_volume(
        a_eid,
        LogicalVolume(
            "ECEA",
            "ECAL",
            "ECEA_pcon",
            "SILICON_MIX",
            medium_name="VD_SILICON",
            is_sensitive=True,
            sensitive_type="calorimeter",
        ),
    )
    db.add_placement(a_eid, Placement(child_vol_name="ALEF", name="ALEF_root", parent_vol_name=None))
    db.add_placement(
        a_eid,
        Placement(
            child_vol_name="ECEA",
            name="ECEB",
            parent_vol_name="ALEF",
            copy_no=2,
            transform=Transform3D.from_geant3_angles(90, 180, 90, 90, 180, 0),
            only_flag="ONLY",
        ),
    )
    db.add_magnetic_field(a_eid, MagneticField(name="ALEPH_solenoid", field_type="solenoid_uniform", bz=1.5))
    return d_eid, a_eid


class TestLepacyDB(unittest.TestCase):
    def assertVecAlmostEqual(self, a: tuple[float, ...], b: tuple[float, ...], places: int = 9) -> None:
        self.assertEqual(len(a), len(b))
        for va, vb in zip(a, b):
            self.assertAlmostEqual(va, vb, places=places)

    def test_transform3d_geant3_angles_match_aleph_ageome(self) -> None:
        """Verify GEANT3 GSROTM 6-angle convention against ALEPH ageome.F matrices #1, #2, #3."""
        t_id = Transform3D.from_geant3_angles(90, 0, 90, 90, 0, 0)
        self.assertTrue(t_id.is_orthogonal())
        self.assertAlmostEqual(t_id.determinant(), 1.0, places=12)
        self.assertVecAlmostEqual(t_id.apply((1.0, 2.0, 3.0)), (1.0, 2.0, 3.0))

        t_ry = Transform3D.from_geant3_angles(90, 180, 90, 90, 180, 0, translation=(0.0, 0.0, -2500.0))
        self.assertTrue(t_ry.is_orthogonal())
        self.assertAlmostEqual(t_ry.determinant(), 1.0, places=12)
        self.assertVecAlmostEqual(t_ry.apply((10.0, 20.0, 30.0)), (-10.0, 20.0, -2530.0))

        t_rz = Transform3D.from_geant3_angles(90, 180, 90, 270, 0, 0)
        self.assertTrue(t_rz.is_orthogonal())
        self.assertVecAlmostEqual(t_rz.apply((5.0, -7.0, 9.0)), (-5.0, 7.0, 9.0))

    def test_transform3d_euler_zxz(self) -> None:
        t = Transform3D.from_euler_zxz(math.pi / 2.0, 0.0, 0.0, translation=(10.0, 0.0, 0.0))
        self.assertTrue(t.is_orthogonal())
        self.assertAlmostEqual(t.determinant(), 1.0, places=12)
        self.assertVecAlmostEqual(t.apply((1.0, 0.0, 0.0)), (10.0, 1.0, 0.0))

    def test_shape_validators_all_canonical_types(self) -> None:
        valid_samples = {
            "assembly": {},
            "box": {"dx": 10.0, "dy": 20.0, "dz": 30.0},
            "tube": {"rmin": 53.0, "rmax": 55.0, "dz": 150.0, "phi_start": 0.0, "phi_delta": 2 * math.pi},
            "cone": {"dz": 35.0, "rmin1": 60.0, "rmax1": 61.5, "rmin2": 78.0, "rmax2": 79.5},
            "polycone": {
                "phi_start": 0.0,
                "phi_delta": 2 * math.pi,
                "z": [-100.0, 100.0],
                "rmin": [50.0, 60.0],
                "rmax": [55.0, 65.0],
            },
            "polyhedra": {
                "phi_start": 0.0,
                "phi_delta": 2 * math.pi,
                "num_sides": 6,
                "z": [-50.0, 50.0],
                "rmin": [300.0, 300.0],
                "rmax": [1200.0, 1200.0],
            },
            "trd": {"dx1": 10.0, "dx2": 20.0, "dy1": 5.0, "dy2": 5.0, "dz": 40.0},
            "trap": {
                "dz": 10.0,
                "theta": 0.0,
                "phi": 0.0,
                "h1": 5.0,
                "bl1": 4.0,
                "tl1": 6.0,
                "alpha1": 0.0,
                "h2": 5.0,
                "bl2": 4.0,
                "tl2": 6.0,
                "alpha2": 0.0,
            },
            "arb8": {
                "dz": 10.0,
                "vertices": [[-1, -1], [-1, 1], [1, 1], [1, -1], [-2, -2], [-2, 2], [2, 2], [2, -2]],
            },
            "sphere": {
                "rmin": 100.0,
                "rmax": 105.0,
                "theta_start": 0.2,
                "theta_delta": 0.5,
                "phi_start": 0.0,
                "phi_delta": 0.5,
            },
            "paraboloid": {"rlo": 10.0, "rhi": 50.0, "dz": 40.0},
            "eltube": {"dx": 10.0, "dy": 20.0, "dz": 50.0},
            "hype": {"rmin": 10.0, "rmax": 20.0, "stereo_in": 0.1, "stereo_out": 0.1, "dz": 100.0},
            "cut_tube": {
                "rmin": 10.0,
                "rmax": 20.0,
                "dz": 50.0,
                "phi_start": 0.0,
                "phi_delta": math.pi,
                "n_low": [0, 0, -1],
                "n_high": [0, 0, 1],
            },
            "tessellated": {
                "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]],
                "facets": [[0, 2, 1], [0, 1, 3], [1, 2, 3], [2, 0, 3]],
            },
            "boolean": {},
        }
        self.assertEqual(set(valid_samples.keys()), set(CANONICAL_SHAPES))
        for stype, params in valid_samples.items():
            self.assertEqual(validate_shape_params(stype, params), [], f"Unexpected error for {stype}")

        self.assertTrue(validate_shape_params("box", {"dx": -1.0, "dy": 2.0, "dz": 3.0}))
        self.assertTrue(validate_shape_params("tube", {"rmin": 10.0, "rmax": 5.0, "dz": 20.0}))
        self.assertTrue(validate_shape_params("arb8", {"dz": 10.0, "vertices": [[0, 0]]}))
        self.assertTrue(validate_shape_params("unknown_shape", {}))

    def test_create_validate_summary_and_dump_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "lepacy_test.sqlite"
            with LepacyDatabase.create(db_path, metadata={"generator": "unittest"}) as db:
                _populate_delphi_and_aleph(db)

            with LepacyDatabase.open(db_path, read_only=True) as db:
                meta = db.get_metadata()
                self.assertEqual(meta["schema_version"], SCHEMA_VERSION)
                self.assertEqual(meta["generator"], "unittest")

                report = validate_database(db)
                self.assertTrue(report.ok, f"Unexpected validation errors: {report.errors}")

                summary = db.summary()
                self.assertEqual(summary["elements"], 2)
                self.assertEqual(len(summary["epochs"]), 2)
                by_exp = {e["experiment"]: e for e in summary["epochs"]}
                self.assertEqual(by_exp["delphi"]["boolean_ops"], 1)
                self.assertEqual(by_exp["delphi"]["placements"], 5)
                self.assertEqual(by_exp["aleph"]["tracking_media"], 2)

                d_clean = db.dump_epoch_dict("va0u", experiment="delphi", subsystem="BEA*", mode="clean")
                d_raw = db.dump_epoch_dict("va0u", experiment="delphi", subsystem="BEA*", mode="raw")
                tra1_clean = [p for p in d_clean["placements"] if p["name"] == "TRA1"][0]
                tra1_raw = [p for p in d_raw["placements"] if p["name"] == "TRA1"][0]
                self.assertAlmostEqual(tra1_clean["translation_mm"][2], -2146.1)
                self.assertAlmostEqual(tra1_raw["translation_mm"][2], -2146.0)
                solid_names = {s["name"] for s in d_clean["solids"]}
                self.assertTrue({"BEA_asm", "TRA_union", "TRA_main", "TRA_flange"}.issubset(solid_names))

    def test_validator_catches_errors(self) -> None:
        with LepacyDatabase.create(":memory:") as db:
            eid = db.add_epoch(Epoch(experiment="test", tag="broken"))
            db.add_material(eid, Material(name="EMPTY_MIX", density_g_cm3=1.0, is_mixture=True))
            db.add_solid(eid, Solid("BAD_BOX", "box", {"dx": -5.0, "dy": 5.0, "dz": 5.0}))
            db.add_solid(eid, Solid("ORPHAN_BOOL", "boolean", {}))
            db.add_logical_volume(eid, LogicalVolume("V1", "SYS", "BAD_BOX", material_name=None))
            db.add_logical_volume(eid, LogicalVolume("V2", "SYS", "ORPHAN_BOOL", material_name="EMPTY_MIX"))
            bad_rot = Transform3D(r00=2.0)
            db.add_placement(eid, Placement(child_vol_name="V2", name="p1", parent_vol_name="V1", transform=bad_rot))
            db.add_placement(eid, Placement(child_vol_name="V1", name="p2", parent_vol_name="V2"))

            report = validate_database(db)
            self.assertFalse(report.ok)
            joined = "\n".join(report.errors)
            for expected in (
                "no material_components",
                "must be > 0",
                "no matching boolean_ops row",
                "must specify a material_id",
                "non-orthogonal rotation",
                "Cycle detected in placements",
                "no root",
            ):
                self.assertIn(expected, joined)

    def test_validator_catches_boolean_cycle_and_cli_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "bad_bool.sqlite"
            with LepacyDatabase.create(db_path) as db:
                eid = db.add_epoch(Epoch(experiment="test", tag="bool_cycle"))
                db.add_solid(eid, Solid("B1", "boolean", {}))
                db.add_solid(eid, Solid("B2", "boolean", {}))
                db.add_boolean_op(eid, BooleanOp("B1", "union", "B2", "B2"))
                db.add_boolean_op(eid, BooleanOp("B2", "subtraction", "B1", "B1"))
                report = validate_database(db)
                self.assertFalse(report.ok)
                self.assertIn("Cycle detected in boolean_ops", "\n".join(report.errors))

            self.assertEqual(cli_main(["validate", str(db_path)]), 1)

    def test_cli_commands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "cli_test.sqlite"
            with LepacyDatabase.create(db_path) as db:
                _populate_delphi_and_aleph(db)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["validate", str(db_path)])
            self.assertEqual(rc, 0)
            self.assertIn("OK:", buf.getvalue())

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["summary", str(db_path)])
            self.assertEqual(rc, 0)
            summary = json.loads(buf.getvalue())
            self.assertEqual(len(summary["epochs"]), 2)

            out_json = Path(td) / "delphi_bea.json"
            rc = cli_main(
                ["dump-json", str(db_path), "--epoch", "va0u", "--subsystem", "BEA*", "-o", str(out_json)]
            )
            self.assertEqual(rc, 0)
            dumped = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(dumped["epoch"]["experiment"], "delphi")


if __name__ == "__main__":
    unittest.main()
