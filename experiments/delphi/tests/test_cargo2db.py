"""Unit tests for the DELPHI CARGO ASCII -> LEPacy SQLite converter (`cargo2db`)."""

from __future__ import annotations

import json
import math
import sqlite3
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
for extra in (REPO_ROOT / "experiments" / "delphi" / "tools", REPO_ROOT / "common" / "python"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from cargo2db.cargo_parser import normalize_delphi_date, parse_cargo_files
from cargo2db.cli import main as cli_main
from cargo2db.converter import convert_cargo_to_db
from cargo2db.shapes import build_comg_solids, lower_primitive_shape, parse_comg_expression
from cargo2db.transforms import (
    compose_transforms,
    invert_transform,
    is_identity_transform,
    mtrx_to_transform3d,
    refr_to_transform3d,
)
from lepacy_db.database import LepacyDatabase
from lepacy_db.models import Transform3D
from lepacy_db.validate import validate_database

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
MINI_ASC = FIXTURES_DIR / "mini_delphi.asc"
MINI_UPD = FIXTURES_DIR / "mini_delphi_update.asc"


def _signed_volume_and_watertight(params: dict) -> tuple[float, int]:
    verts = params["vertices"]
    facets = params["facets"]
    vol6 = 0.0
    edges: Counter[tuple[int, int]] = Counter()
    for f in facets:
        v0 = verts[f[0]]
        for i in range(1, len(f) - 1):
            v1, v2 = verts[f[i]], verts[f[i + 1]]
            vol6 += (
                v0[0] * (v1[1] * v2[2] - v1[2] * v2[1])
                + v0[1] * (v1[2] * v2[0] - v1[0] * v2[2])
                + v0[2] * (v1[0] * v2[1] - v1[1] * v2[0])
            )
        for i in range(len(f)):
            edges[(f[i], f[(i + 1) % len(f)])] += 1
    unmatched = sum(abs(cnt - edges.get((b, a), 0)) for (a, b), cnt in edges.items())
    return vol6 / 6.0, unmatched


class TestDelphiDatesAndParser(unittest.TestCase):
    def test_y2k_date_normalization(self) -> None:
        self.assertEqual(normalize_delphi_date("880101", "0"), "1988-01-01T00:00:00")
        self.assertEqual(normalize_delphi_date("980401", "114330"), "1998-04-01T11:43:30")
        self.assertEqual(normalize_delphi_date("1000101", "0"), "2000-01-01T00:00:00")
        self.assertEqual(normalize_delphi_date("1010507", "143022"), "2001-05-07T14:30:22")
        self.assertIsNone(normalize_delphi_date("0", "0"))

    def test_update_flags_and_vp_filter(self) -> None:
        # Before Y2K update: DROP still present, NEW2 absent, TUBE z=0
        cdb_99 = parse_cargo_files([MINI_ASC, MINI_UPD], vp="1999-12-31")
        self.assertIn("/EMF1/DROP", cdb_99.detg)
        self.assertNotIn("/EMF1/NEW2", cdb_99.detg)
        self.assertEqual(cdb_99.detg["/BEA*/TUBE"].get_floats("REFR"), [0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        self.assertEqual(cdb_99.calb_skipped, 1)
        self.assertEqual(cdb_99.vp_skipped, 3)

        # At 2000-06-01: .F updates TUBE REFR (preserving SHAP), .W deletes DROP, 2001 NEW2 still skipped
        cdb_00 = parse_cargo_files([MINI_ASC, MINI_UPD], vp="2000-06-01")
        self.assertNotIn("/EMF1/DROP", cdb_00.detg)
        self.assertNotIn("/EMF1/NEW2", cdb_00.detg)
        self.assertEqual(cdb_00.detg["/BEA*/TUBE"].get_floats("REFR"), [0.0, 0.0, 2.5, 0.0, 0.0, 0.0])
        self.assertEqual(cdb_00.detg["/BEA*/TUBE"].get_tokens("SHAP")[0], "CYL1")

        # Full merge without VP: 2001 NEW2 included
        cdb_all = parse_cargo_files([MINI_ASC, MINI_UPD])
        self.assertIn("/EMF1/NEW2", cdb_all.detg)
        self.assertEqual(cdb_all.detg["/EMF1/NEW2"].valid_from, "2001-05-07T14:30:22")


class TestDelphiTransforms(unittest.TestCase):
    def test_vdx_refr_matches_mtrx_and_user_survey(self) -> None:
        """Cross-check ddapp600.car DXMATR+DL4MTX against real DELPHI VDX MD13 ladder."""
        t_mtrx = mtrx_to_transform3d(
            [
                0.7909800, -6.008160, -10.59350,
                -0.9914452, 0.1305236, 0.0,
                -0.1305236, -0.9914452, 0.0,
                0.0, 0.0, 0.9999999,
            ]
        )
        t_refr = refr_to_transform3d([0.7909800, -6.008160, -10.59350, 172.5, 0.0, 0.0])

        self.assertTrue(t_mtrx.is_orthogonal(tol=1e-12))
        self.assertTrue(t_refr.is_orthogonal(tol=1e-12))
        self.assertAlmostEqual(t_mtrx.determinant(), 1.0, places=12)
        self.assertAlmostEqual(t_refr.determinant(), 1.0, places=12)

        # Both must map local ladder endpoint (-9.55, 0, -28.65) mm to survey (17.3781, -58.8351, -134.585) mm
        p_m = t_mtrx.apply((-9.55, 0.0, -28.65))
        p_r = t_refr.apply((-9.55, 0.0, -28.65))
        for a, b in zip(p_m, p_r):
            self.assertAlmostEqual(a, b, places=3)
        self.assertAlmostEqual(p_m[0], 17.3781, places=2)
        self.assertAlmostEqual(p_m[1], -58.8351, places=2)
        self.assertAlmostEqual(p_m[2], -134.585, places=2)

    def test_compose_and_invert(self) -> None:
        t1 = refr_to_transform3d([1.5, -2.0, 3.0, 37.0, 22.0, -14.0])
        t2 = invert_transform(t1)
        prod = compose_transforms(t1, t2)
        self.assertTrue(is_identity_transform(prod, pos_tol=1e-9, rot_tol=1e-9))


class TestDelphiShapesAndComg(unittest.TestCase):
    def test_primitive_shapes_and_watertight_meshes(self) -> None:
        # BRIK
        s_brik = lower_primitive_shape("b", ["BRIK", "2", "4", "6"])
        self.assertEqual(s_brik.shape_type, "box")
        self.assertEqual(s_brik.params, {"dx": 10.0, "dy": 20.0, "dz": 30.0})

        # Centered vs off-center CYL1
        s_cyl_c = lower_primitive_shape("c1", ["CYL1", "0", "360", "5", "10", "-20", "20"])
        self.assertEqual(s_cyl_c.shape_type, "tube")
        self.assertAlmostEqual(s_cyl_c.params["dz"], 200.0)

        s_cyl_o = lower_primitive_shape("c2", ["CYL1", "0", "360", "5", "10", "10", "50"])
        self.assertEqual(s_cyl_o.shape_type, "polycone")
        self.assertEqual(s_cyl_o.params["z"], [100.0, 500.0])

        # CYL2 sloped polycone (RIB* barrel)
        s_cyl2 = lower_primitive_shape("c3", ["CYL2", "0", "360", "123", "197", "-161", "161", "-195.8", "195.8"])
        self.assertEqual(s_cyl2.shape_type, "polycone")
        self.assertEqual(s_cyl2.params["z"], [-1958.0, -1610.0, 1610.0, 1958.0])

        # Centered SPHE -> sphere
        s_sph_c = lower_primitive_shape("sc", ["SPHE", "10", "12", "0", "0", "0", "0", "0", "30", "60", "0", "90"])
        self.assertEqual(s_sph_c.shape_type, "sphere")

        # Off-center PARA (RIB* MA8A) & SPHE (RIF1 MA8A) -> watertight meshes at physical radii
        s_para = lower_primitive_shape(
            "para", ["PARA", "40.1", "40.7", "147.46", "19.41", "-17.29", "95.23", "7.5", "91.1", "99.36", "0", "15"]
        )
        self.assertEqual(s_para.shape_type, "tessellated")
        vol, unm = _signed_volume_and_watertight(s_para.params)
        self.assertGreater(vol, 0.0)
        self.assertEqual(unm, 0)
        # Check mirror radial shell sits around r ~ 1850..1900 mm
        rs = [math.hypot(v[0], v[1]) for v in s_para.params["vertices"]]
        self.assertTrue(1800.0 < min(rs) and max(rs) < 1950.0)

        s_sphe = lower_primitive_shape(
            "sphe", ["SPHE", "119.4", "120", "44.08", "12.07", "-140.3", "0", "0", "160.333", "168", "0", "30"]
        )
        self.assertEqual(s_sphe.shape_type, "tessellated")
        vol_s, unm_s = _signed_volume_and_watertight(s_sphe.params)
        self.assertGreater(vol_s, 0.0)
        self.assertEqual(unm_s, 0)
        zs = [v[2] for v in s_sphe.params["vertices"]]
        self.assertTrue(-2650.0 < min(zs) and max(zs) < -2450.0)

    def test_comg_precedence_and_parenthesized_ref(self) -> None:
        ast = parse_comg_expression("1 - 2 * 3:1")
        self.assertEqual(ast.kind, "binop")
        self.assertEqual(ast.value, "-")
        self.assertEqual(ast.right.kind, "binop")
        self.assertEqual(ast.right.value, "*")
        self.assertEqual(ast.right.right.kind, "ref")

        res = build_comg_solids(
            "cmp",
            "(1+2):1 + (1+2):2",
            shape_map={1: ["BRIK", "2", "2", "2"], 2: ["BRIK", "1", "4", "1"]},
            ref_map={
                1: refr_to_transform3d([5, 0, 0, 0, 0, 0]),
                2: refr_to_transform3d([-5, 0, 0, 0, 0, 0]),
            },
        )
        # Left branch had REF1 (+50 mm in x), so frame_offset = (+50, 0, 0) mm and
        # right operand relative offset in root boolean = (-100, 0, 0) mm.
        self.assertAlmostEqual(res.frame_offset.tx, 50.0)
        root_bop = [b for b in res.boolean_ops if b.solid_name == res.root_solid_name][0]
        self.assertEqual(root_bop.op, "union")
        self.assertAlmostEqual(root_bop.transform.tx, -100.0)


class TestEndToEndConversionAndCli(unittest.TestCase):
    def test_full_fixture_conversion_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "mini_delphi.sqlite"
            stats = convert_cargo_to_db(
                [MINI_ASC, MINI_UPD],
                db_path,
                tag="mini_2001",
            )
            self.assertEqual(stats.unresolved_repls, [])
            self.assertEqual(stats.missing_materials, set())
            self.assertEqual(stats.synthesized_parents, [])
            self.assertEqual(stats.materials_written, 5)
            self.assertEqual(stats.sensing_devices_written, 1)
            self.assertEqual(stats.shared_repl_placements, 1)  # PLP2 shares PLP1; PLP3 overrides material

            with LepacyDatabase.open(db_path, read_only=True) as db:
                rep = validate_database(db)
                self.assertTrue(rep.ok, f"Validation errors: {rep.errors}")
                summ = db.summary()["epochs"][0]
                self.assertEqual(summ["experiment"], "delphi")
                self.assertEqual(summ["magnetic_fields"], 1)
                self.assertEqual(summ["sensing_devices"], 1)

                # Verify DSTARS padding ('FE  ' -> 'FE**') on /VD**/PLP4
                mat_row = db.conn.execute(
                    "SELECT m.name, lv.is_sensitive, lv.sensitive_type "
                    "FROM logical_volumes lv JOIN materials m ON lv.material_id=m.id "
                    "WHERE lv.source_path='/VD**/PLP4'"
                ).fetchone()
                self.assertEqual(mat_row["name"], "FE**")
                self.assertEqual(mat_row["is_sensitive"], 0)
                self.assertIsNone(mat_row["sensitive_type"])

                # Verify active silicon wafer /VD**/PLP1 (SI**) is tagged sensitive tracker,
                # while passive material-override /VD**/PLP3 (AL**) is NOT sensitive.
                sens_rows = {
                    r["source_path"]: (r["is_sensitive"], r["sensitive_type"])
                    for r in db.conn.execute(
                        "SELECT source_path, is_sensitive, sensitive_type FROM logical_volumes "
                        "WHERE source_path IN ('/VD**/PLP1', '/VD**/PLP3', '/BEA*/TUBE')"
                    )
                }
                self.assertEqual(sens_rows["/VD**/PLP1"], (1, "tracker"))
                self.assertEqual(sens_rows["/VD**/PLP3"], (0, None))
                self.assertEqual(sens_rows["/BEA*/TUBE"], (0, None))

                # Verify COMG frame_offset compensation on /BEA*/COMP and its child /BEA*/COMP/SUB1:
                # COMP had REFR z=+100 mm and frame_offset x=+50 mm -> placement at (50, 0, 100) mm.
                # SUB1 had REFR z=+10 mm in DELPHI frame -> placement inside COMP at (-50, 0, 10) mm,
                # so global position of SUB1 = (50, 0, 100) + (-50, 0, 10) = (0, 0, 110) mm!
                p_comp = db.conn.execute(
                    "SELECT tx, ty, tz FROM placements WHERE source_path='/BEA*/COMP'"
                ).fetchone()
                p_sub1 = db.conn.execute(
                    "SELECT tx, ty, tz FROM placements WHERE source_path='/BEA*/COMP/SUB1'"
                ).fetchone()
                self.assertAlmostEqual(p_comp["tx"], 50.0)
                self.assertAlmostEqual(p_comp["tz"], 100.0)
                self.assertAlmostEqual(p_sub1["tx"], -50.0)
                self.assertAlmostEqual(p_sub1["tz"], 10.0)

                # Verify all tessellated solids in DB are watertight with positive volume
                for row in db.conn.execute("SELECT name, params_json FROM solids WHERE shape_type='tessellated'"):
                    vol, unm = _signed_volume_and_watertight(json.loads(row["params_json"]))
                    self.assertGreater(vol, 0.0, f"Non-positive volume for {row['name']}")
                    self.assertEqual(unm, 0, f"Non-watertight mesh for {row['name']}")

    def test_cli_subsystem_filter_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "vd_only.sqlite"
            rc = cli_main(
                [
                    "convert",
                    str(MINI_ASC),
                    "-o",
                    str(db_path),
                    "--tag",
                    "vd_test",
                    "--subsystems",
                    "VD",
                    "--validate",
                    "--json",
                ]
            )
            self.assertEqual(rc, 0)
            with sqlite3.connect(db_path) as conn:
                subs = {r[0] for r in conn.execute("SELECT DISTINCT subsystem FROM logical_volumes")}
            self.assertEqual(subs, {"DELF", "VD"})


if __name__ == "__main__":
    unittest.main()
