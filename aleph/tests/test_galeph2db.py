"""Self-contained unit tests for ALEPH BOS DAF reader and Tier-1 ``galeph2db`` converter."""

from __future__ import annotations

import math
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
for extra in (REPO_ROOT / "aleph" / "tools", REPO_ROOT / "common" / "python"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from galeph2db.bos_daf import (
    BOS_DAF_MAGIC,
    BosBankStore,
    BosDafFile,
    ascii_to_ints,
    float_to_int,
)
from galeph2db.converter import convert_aleph_to_db
from galeph2db.geant3_builder import Geant3Builder, lower_geant3_shape
from lepacy_db.database import LepacyDatabase
from lepacy_db.validate import validate_database


def _write_synthetic_daf(path: Path, banks: list[tuple[str, int, list[int]]]) -> None:
    """Write a minimal valid little-endian BOS DAF file (including multi-record banks)."""
    words_per_rec = 1024
    first_dir_rec = 20
    n_dir_recs = 1
    total_recs = 20
    recs: dict[int, list[int]] = {r: [0] * words_per_rec for r in range(1, total_recs + 1)}

    # Master header in record 3
    recs[3][0] = words_per_rec
    recs[3][1] = total_recs
    recs[3][2] = 4
    recs[3][3] = first_dir_rec
    recs[3][4] = n_dir_recs
    recs[3][5] = BOS_DAF_MAGIC
    recs[3][6] = BOS_DAF_MAGIC

    # Write data banks starting at record 4
    cur_rec = 4
    dir_entries: list[int] = []
    for name, nr, payload in banks:
        name_i = ascii_to_ints(name, 1)[0]
        start_rec = cur_rec
        remaining = list(payload)
        while remaining:
            seg = remaining[: words_per_rec - 5]
            remaining = remaining[len(seg) :]
            rw = recs[cur_rec]
            rw[0] = 4 + len(seg)
            rw[1] = name_i
            rw[2] = nr
            rw[3] = BOS_DAF_MAGIC
            rw[4] = len(seg)
            rw[5 : 5 + len(seg)] = seg
            cur_rec += 1
        dir_entries.extend([name_i, nr, BOS_DAF_MAGIC, len(payload), start_rec])

    # Directory record at record 20
    dr = recs[first_dir_rec]
    dr[0] = 4 + len(dir_entries)
    dr[1] = ascii_to_ints("+DIR", 1)[0]
    dr[4] = len(dir_entries)
    dr[5 : 5 + len(dir_entries)] = dir_entries

    raw = bytearray()
    for r in range(1, total_recs + 1):
        raw.extend(struct.pack(f"<{words_per_rec}i", *recs[r]))
    path.write_bytes(bytes(raw))


def _build_synthetic_aleph_store() -> BosBankStore:
    """Create a tiny self-contained BOS store covering ADBR, BP, VD (agvf96), IT, and SI (agsi92)."""
    s = BosBankStore()

    # ADBR(0): two epochs (199400 LEP1 and 200000 LEP2)
    s.add_table(
        "ADBR",
        0,
        16,
        [
            [199400, 25000, 3, 6, 4, 5, 6, 4, 1, 5, 1, 1, 2, 2, 3, 4],
            [200000, 53000, 4, 12, 9, 9, 13, 7, 3, 11, 1, 2, 2, 2, 10, 11],
        ],
    )

    # BPG1(3): minimal beam pipe bounds (rmax = 5.5 cm, zmax = 240 cm)
    bpg_row = [0] * 10
    bpg_row[7] = float_to_int(5.3)
    bpg_row[8] = float_to_int(5.5)
    bpg_row[9] = float_to_int(240.0)
    s.add_table("BPG1", 3, 10, [bpg_row])

    # COG1(1): coil inner radius 248 cm, thickness 44 cm, z 341 cm; row 2 solenoid R=264.7 cm
    cog_r1 = [0] * 12
    cog_r1[7] = float_to_int(248.0)
    cog_r1[8] = float_to_int(44.0)
    cog_r1[9] = float_to_int(0.0)
    cog_r1[10] = float_to_int(341.0)
    cog_r2 = [0] * 12
    cog_r2[7] = float_to_int(264.7)
    s.add_table("COG1", 1, 12, [cog_r1, cog_r2])

    # BP AGGEAN tables (setup 4): vacuum tube BVAC inside beryllium pipe BTUB placed in ALEF
    s.add_table(
        "BMAT",
        4,
        9,
        [ascii_to_ints("OXYGEN", 4) + [float_to_int(16.0), float_to_int(8.0), float_to_int(0.0014), float_to_int(0.0), float_to_int(0.0)]],
    )
    s.add_table(
        "BMIX",
        4,
        6,
        [ascii_to_ints("GLASS SiO2", 4) + ascii_to_ints("ELEM", 1) + [float_to_int(2.64)]],
    )
    s.add_table(
        "BMEL",
        3,
        6,
        [
            [1] + ascii_to_ints("SILICON", 4) + [1],
            [1] + ascii_to_ints("OXYGEN", 4) + [2],
        ],
    )
    s.add_table(
        "BTME",
        4,
        16,
        [
            ascii_to_ints("BEAM VACUUM MED", 4) + ascii_to_ints("VACUUM", 4) + [float_to_int(10.0), float_to_int(1.0), float_to_int(0.1), float_to_int(0.01), float_to_int(0.1), 0, 0, 3],
            ascii_to_ints("BERIL PIPE MED", 4) + ascii_to_ints("BERILLIUM", 4) + [float_to_int(10.0), float_to_int(1.0), float_to_int(0.1), float_to_int(0.01), float_to_int(0.1), 0, 0, 3],
        ],
    )
    s.add_table(
        "BVOL",
        4,
        9,
        [
            ascii_to_ints("BTUB", 1) + ascii_to_ints("TUBE", 1) + [2, 3, float_to_int(0.0), float_to_int(5.4), float_to_int(100.0), 0, 0],
            ascii_to_ints("BVAC", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(0.0), float_to_int(5.3), float_to_int(100.0), 0, 0],
        ],
    )
    s.add_table(
        "BPOS",
        4,
        8,
        [
            ascii_to_ints("BTUB", 1) + ascii_to_ints("ALEF", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0],
            ascii_to_ints("BVAC", 1) + ascii_to_ints("BTUB", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0],
        ],
    )

    # VD AGGEAN tables (setup 8..12, agvf96)
    s.add_table(
        "VTME",
        8,
        16,
        [
            ascii_to_ints("VDET AIR", 4) + ascii_to_ints("AIR", 4) + [float_to_int(10.0), float_to_int(1.0), float_to_int(0.1), float_to_int(0.01), float_to_int(0.1), 0, 0, 3],
            ascii_to_ints("VDET SILICON", 4) + ascii_to_ints("SILICON", 4) + [float_to_int(10.0), float_to_int(0.1), float_to_int(0.1), float_to_int(0.005), float_to_int(0.01), 1, 0, 3],
        ],
    )
    s.add_table(
        "VVOL",
        8,
        9,
        [
            ascii_to_ints("VDET", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(5.6), float_to_int(13.0), float_to_int(25.0), 0, 0],
            ascii_to_ints("VFSI", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.1), float_to_int(2.6), float_to_int(20.0), 0, 0],
            ascii_to_ints("VSWA", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.02), float_to_int(2.5), float_to_int(19.0), 0, 0],
            ascii_to_ints("VWSS", 1) + ascii_to_ints("BOX", 1) + [2, 3, float_to_int(0.015), float_to_int(2.4), float_to_int(18.0), 0, 0],
            ascii_to_ints("VEPS", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.02), float_to_int(2.0), float_to_int(1.0), 0, 0],
            ascii_to_ints("VFPB", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.05), float_to_int(2.0), float_to_int(1.0), 0, 0],
            ascii_to_ints("VOUP", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.05), float_to_int(1.0), float_to_int(18.0), 0, 0],
            ascii_to_ints("VOKE", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.05), float_to_int(1.0), float_to_int(15.0), 0, 0],
            ascii_to_ints("VOPI", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.05), float_to_int(1.0), float_to_int(1.0), 0, 0],
            ascii_to_ints("VMEO", 1) + ascii_to_ints("BOX", 1) + [1, 3, float_to_int(0.05), float_to_int(1.0), float_to_int(1.0), 0, 0],
        ],
    )
    s.add_table(
        "VPOS",
        8,
        8,
        [
            ascii_to_ints("VDET", 1) + ascii_to_ints("CDET", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0],
            ascii_to_ints("VSWA", 1) + ascii_to_ints("VFSI", 1) + ascii_to_ints("ONLY", 1) + [0, 1, float_to_int(0.02), 0, 0],
            ascii_to_ints("VWSS", 1) + ascii_to_ints("VSWA", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0],
            ascii_to_ints("VEPS", 1) + ascii_to_ints("VFSI", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, float_to_int(18.5)],
        ],
    )
    s.add_table("VDLA", 8, 3, [[float_to_int(6.27), float_to_int(0.2), 1]])
    s.add_table("VSLT", 9, 3, [[1, float_to_int(0.0), 1], [1, float_to_int(math.pi), 2]])
    s.add_table("VZPW", 8, 1, [[float_to_int(-16.0)], [float_to_int(16.0)]])

    # IT AGGEAN tables (setup 9)
    s.add_table(
        "ITME",
        1,
        16,
        [ascii_to_ints("ITC sensitive", 4) + ascii_to_ints("ARGON GAS", 4) + [float_to_int(10.0), float_to_int(1.0), float_to_int(0.1), float_to_int(0.01), float_to_int(0.1), 1, 0, 3]],
    )
    s.add_table(
        "IVOL",
        2,
        9,
        [ascii_to_ints("ITC", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(16.0), float_to_int(26.0), float_to_int(100.0), 0, 0]],
    )
    s.add_table(
        "IPOS",
        3,
        8,
        [ascii_to_ints("ITC", 1) + ascii_to_ints("CDET", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0]],
    )

    # SI AGGEAN tables + SIGO (agsi92)
    s.add_table(
        "STME",
        1,
        16,
        [
            ascii_to_ints("SCAL VOLUME", 4) + ascii_to_ints("AIR", 4) + [float_to_int(10.0), float_to_int(1.0), float_to_int(0.1), float_to_int(0.01), float_to_int(0.1), 0, 0, 3],
            ascii_to_ints("SCAL SI", 4) + ascii_to_ints("SILICON", 4) + [float_to_int(10.0), float_to_int(0.1), float_to_int(0.1), float_to_int(0.005), float_to_int(0.01), 1, 0, 3],
        ],
    )
    s.add_table(
        "SVOL",
        1,
        9,
        [
            ascii_to_ints("SACT", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(6.0), float_to_int(15.0), float_to_int(10.0), 0, 0],
            ascii_to_ints("SMOD", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(6.0), float_to_int(14.5), float_to_int(0.4), 0, 0],
            ascii_to_ints("SSN1", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(6.0), float_to_int(14.5), float_to_int(0.1), 0, 0],
            ascii_to_ints("SSN2", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(6.0), float_to_int(14.5), float_to_int(0.1), 0, 0],
            ascii_to_ints("SSN3", 1) + ascii_to_ints("TUBE", 1) + [1, 3, float_to_int(6.0), float_to_int(14.5), float_to_int(0.1), 0, 0],
            ascii_to_ints("SKAP", 1) + ascii_to_ints("TUBS", 1) + [1, 5, float_to_int(6.1), float_to_int(14.4), float_to_int(0.05), float_to_int(0.0), float_to_int(22.5)],
            ascii_to_ints("SSIL", 1) + ascii_to_ints("TUBS", 1) + [2, 5, float_to_int(6.1), float_to_int(14.4), float_to_int(0.02), float_to_int(0.0), float_to_int(22.5)],
            ascii_to_ints("SCRM", 1) + ascii_to_ints("TUBS", 1) + [1, 5, float_to_int(6.1), float_to_int(14.4), float_to_int(0.03), float_to_int(0.0), float_to_int(22.5)],
        ],
    )
    s.add_table(
        "SROT",
        1,
        6,
        [
            [float_to_int(90.0), float_to_int(3.75), float_to_int(90.0), float_to_int(93.75), 0, 0],
            [float_to_int(90.0), float_to_int(356.25), float_to_int(90.0), float_to_int(86.25), 0, 0],
        ],
    )
    s.add_table(
        "SPOS",
        6,
        8,
        [
            ascii_to_ints("SACT", 1) + ascii_to_ints("ECEA", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, float_to_int(255.0)],
            ascii_to_ints("SACT", 1) + ascii_to_ints("ECEB", 1) + ascii_to_ints("ONLY", 1) + [0, 2, 0, 0, float_to_int(255.0)],
            ascii_to_ints("SSN1", 1) + ascii_to_ints("SMOD", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, float_to_int(-0.2)],
            ascii_to_ints("SSN2", 1) + ascii_to_ints("SMOD", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0],
            ascii_to_ints("SSN3", 1) + ascii_to_ints("SMOD", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, float_to_int(0.2)],
            ascii_to_ints("SSIL", 1) + ascii_to_ints("SKAP", 1) + ascii_to_ints("ONLY", 1) + [0, 1, 0, 0, 0],
        ],
    )
    sigo_row = [0] * 18
    sigo_row[0] = 2
    sigo_row[1] = 16
    sigo_row[2] = 32
    sigo_row[3] = 12
    sigo_row[10] = float_to_int(1.0)
    sigo_row[12] = float_to_int(1.0)
    sigo_row[13] = float_to_int(1.0)
    sigo_row[15] = float_to_int(0.05)
    s.add_table("SIGO", 20000, 18, [sigo_row])

    return s


class TestBosDafAndGeant3Lowering(unittest.TestCase):
    def test_synthetic_daf_single_and_multi_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            daf_path = Path(tmp) / "test.daf"
            # Multi-record bank: 1500 words (spans 2 records of 1024 words)
            big_payload = [3, 499] + list(range(3 * 499))
            adbr_payload = [16, 1, 200000, 53000, 4, 12, 9, 9, 13, 7, 3, 11, 1, 2, 2, 2, 10, 11]
            _write_synthetic_daf(daf_path, [("ADBR", 0, adbr_payload), ("BIGB", 7, big_payload)])

            daf = BosDafFile(daf_path)
            self.assertEqual(daf.total_banks, 2)
            ep = daf.resolve_epoch(period=200000)
            self.assertEqual(ep.first_run, 53000)
            self.assertEqual(ep.setup("VD"), 12)
            self.assertEqual(ep.setup("SI"), 10)

            tbl = daf.algtdb("BIGB", 10)
            self.assertIsNotNone(tbl)
            assert tbl is not None
            self.assertEqual(tbl.ncol, 3)
            self.assertEqual(tbl.nrow, 499)
            self.assertEqual(tbl.itabl(1, 1), 0)
            self.assertEqual(tbl.itabl(499, 3), 3 * 499 - 1)

    def test_geant3_shape_lowering_and_agmix(self) -> None:
        st, p = lower_geant3_shape("b", "BOX", [1.0, 2.0, 3.0])
        self.assertEqual(st, "box")
        self.assertEqual(p, {"dx": 10.0, "dy": 20.0, "dz": 30.0})

        st, p = lower_geant3_shape("ts", "TUBS", [1.0, 2.0, 5.0, 350.0, 10.0])
        self.assertEqual(st, "tube")
        self.assertAlmostEqual(p["phi_delta"], math.radians(20.0))

        st, p = lower_geant3_shape("pc", "PCON", [0.0, 360.0, 2.0, 10.0, 1.0, 2.0, -10.0, 1.0, 3.0])
        self.assertEqual(st, "polycone")
        self.assertEqual(p["z"], [-100.0, 100.0])
        self.assertEqual(p["rmax"], [30.0, 20.0])

        st, p = lower_geant3_shape("t1", "TRD1", [1.0, 2.0, 3.0, 4.0])
        self.assertEqual(st, "trd")
        self.assertEqual((p["dx1"], p["dx2"], p["dy1"], p["dy2"], p["dz"]), (10.0, 20.0, 30.0, 30.0, 40.0))

        st, p = lower_geant3_shape("pa", "PARA", [1.0, 2.0, 3.0, 15.0, 5.0, 0.0])
        self.assertEqual(st, "trap")
        self.assertAlmostEqual(p["alpha1"], math.radians(15.0))
        self.assertEqual(p["bl1"], 10.0)

        # AGMIX thickness weighting: 1 cm Al (2.70) + 1 cm Cu (8.96) -> rho = 5.83
        g3 = Geant3Builder()
        g3.gmate()
        _, _, ww, dens = g3.agmix([9, 11], [1.0, 1.0])
        self.assertAlmostEqual(dens, 0.5 * (2.70 + 8.96), places=4)
        self.assertAlmostEqual(ww[0] + ww[1], 1.0, places=6)


class TestEndToEndTier1Conversion(unittest.TestCase):
    def test_synthetic_aleph_tier1_conversion_and_validation(self) -> None:
        store = _build_synthetic_aleph_store()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "mini_aleph.sqlite"
            stats = convert_aleph_to_db(store, db_path, period=200000)

            self.assertEqual(stats.period, 200000)
            self.assertEqual(stats.subsystems_built, ["BP", "VD", "IT", "SI"])
            self.assertEqual(stats.vdet_faces_placed, 2)
            self.assertEqual(stats.scal_layers_placed, 12)
            self.assertEqual(stats.sensitive_volumes, 3)  # VWSS, ITC, SSIL
            self.assertEqual(stats.magnetic_fields, 1)

            with LepacyDatabase.open(db_path, read_only=True) as db:
                rep = validate_database(db)
                self.assertTrue(rep.ok, f"Validation errors: {rep.errors}")
                summ = db.summary()["epochs"][0]
                self.assertEqual(summ["experiment"], "aleph")
                self.assertEqual(summ["magnetic_fields"], 1)

            with sqlite3.connect(db_path) as conn:
                conn.row_factory = sqlite3.Row
                sens = {
                    r["name"]: (r["subsystem"], r["sensitive_type"])
                    for r in conn.execute(
                        "SELECT name, subsystem, sensitive_type FROM logical_volumes WHERE is_sensitive=1"
                    )
                }
                self.assertEqual(
                    sens,
                    {
                        "VWSS": ("VD", "tracker"),
                        "ITC": ("IT", "tracker"),
                        "SSIL": ("SI", "calorimeter"),
                    },
                )
                bf = conn.execute("SELECT bz, r_max_mm FROM magnetic_fields").fetchone()
                self.assertAlmostEqual(bf["bz"], 1.5)
                self.assertAlmostEqual(bf["r_max_mm"], 2647.0, places=2)


if __name__ == "__main__":
    unittest.main()
