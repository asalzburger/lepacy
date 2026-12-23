"""Self-contained unit tests for ALEPH BOS DAF reader and Tier-1 ``galeph2db`` converter."""

from __future__ import annotations

import math
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
for extra in (REPO_ROOT / "experiments" / "aleph" / "tools", REPO_ROOT / "common" / "python"):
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

    # COG1(1): 11 rows for full agcoil.F build
    cog_rows = []
    cog_specs = [
        (248.0, 44.0, 0.0, 350.0),    # 1: overall coil
        (264.7, 0.0, 0.0, 300.0),     # 2: solenoid radius / central body z
        (248.0, 44.0, 341.0, 9.0),    # 3: endplate (9 cm INOX)
        (0.0, 6.0, 331.0, 6.0),       # 4: reinforcement ring dr=6, zwi=6
        (0.0, 6.0, 45.8, 6.0),        # 5: middle ring 1
        (0.0, 6.0, 92.1, 6.0),        # 6: middle ring 2
        (0.0, 6.0, 138.4, 6.0),       # 7: middle ring 3
        (0.0, 6.0, 184.7, 6.0),       # 8: middle ring 4
        (0.0, 6.0, 231.0, 6.0),       # 9: middle ring 5
        (0.0, 6.0, 277.3, 6.0),       # 10: middle ring 6
        (0.0, 2.0, 0.0, 4.0),         # 11: hollow cutout in middle ring
    ]
    for idx, (rin, dr, zmn, zwi) in enumerate(cog_specs, start=1):
        row = [0] * 12
        row[0] = idx
        row[7] = float_to_int(rin)
        row[8] = float_to_int(dr)
        row[9] = float_to_int(zmn)
        row[10] = float_to_int(zwi)
        cog_rows.append(row)
    s.add_table("COG1", 1, 12, cog_rows)

    # TCGD(1): TPC overall dimensions (cols 21..23: Rmin=31, Rmax=180, Zmax=240; cols 24..26: dr/dz=2,3,20)
    tcgd_row = [0] * 33
    tcgd_row[20] = float_to_int(31.0)
    tcgd_row[21] = float_to_int(180.0)
    tcgd_row[22] = float_to_int(240.0)
    tcgd_row[23] = float_to_int(2.0)
    tcgd_row[24] = float_to_int(3.0)
    tcgd_row[25] = float_to_int(20.0)
    s.add_table("TCGD", 1, 33, [tcgd_row])

    # QUG1(1): 4 rows for forward/backward quadrupole + pumping station
    qug_rows = []
    for r_in, r_out, z_min, y_off in (
        (6.0, 27.5, 350.0, 1.5),
        (6.0, 28.0, 315.0, 0.0),
        (6.0, 27.5, 350.0, 1.5),
        (6.0, 28.0, 315.0, 0.0),
    ):
        row = [0] * 13
        row[7] = float_to_int(r_in)
        row[8] = float_to_int(r_out)
        row[9] = float_to_int(z_min)
        row[11] = float_to_int(y_off)
        qug_rows.append(row)
    s.add_table("QUG1", 1, 13, qug_rows)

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

    def test_gsposp_dedup_gsdvn2_and_ecal_plane_solver(self) -> None:
        from galeph2db.ecal import EcalVolumeSolver, _vect4

        # Verify VECT4 intersects x=2, y=3, z=4 planes exactly at (2, 3, 4)
        r = _vect4((1.0, 0.0, 0.0, -2.0), (0.0, 1.0, 0.0, -3.0), (0.0, 0.0, 1.0, -4.0))
        self.assertAlmostEqual(r[0] / r[3], 2.0, places=6)
        self.assertAlmostEqual(r[1] / r[3], 3.0, places=6)
        self.assertAlmostEqual(r[2] / r[3], 4.0, places=6)

        # Verify GSDVN2 phi division creates 12 copies of a single shared TUBS sector
        g3 = Geant3Builder()
        g3.gmate()
        g3.gstmed(1, "AIR", 15)
        g3.gsvolu("EBAL", "TUBE", 1, [185.0, 248.0, 238.0], subsystem="EC")
        g3.gsdvn2("EBAR", "EBAL", 12, 2, c0_deg=-1.874, numed=1, subsystem="EC")
        self.assertIn("EBAR", g3.volumes)
        self.assertEqual(g3.volumes["EBAR"].shape, "TUBS")
        self.assertEqual(g3.volumes["EBAR"].par[3:], [-15.0, 15.0])
        ebar_pls = [p for p in g3.placements if p.child == "EBAR"]
        self.assertEqual(len(ebar_pls), 12)

        # Verify GSPOSP deduplicates identical parameter tuples into one logical volume
        g3.gsvolu("EBSP", "TRD1", 1, [], subsystem="EC")
        v1 = g3.gsposp("EBSP", 1, "EBAL", 0.0, 0.0, 1.0, 0, "ONLY", [10.0, 12.0, 200.0, 0.25])
        v2 = g3.gsposp("EBSP", 2, "EBAL", 0.0, 0.0, 2.0, 0, "ONLY", [10.0, 12.0, 200.0, 0.25])
        v3 = g3.gsposp("EBSP", 3, "EBAL", 0.0, 0.0, 3.0, 0, "ONLY", [12.0, 14.0, 200.0, 0.25])
        self.assertEqual(v1, v2)
        self.assertNotEqual(v1, v3)

        # Verify EcalVolumeSolver decodes EVOL/EVLF/ELNF/ECRP/ESCO/ECGN
        st = BosBankStore()
        ecgn = [0] * 49
        ecgn[42] = float_to_int(-0.0327)
        st.add_table("ECGN", 1, 49, [ecgn])
        esco = [0] * 27
        esco[21] = 2
        st.add_table("ESCO", 1, 27, [[0] * 27, esco])
        st.add_table("EVOL", 1, 10, [[1] + ascii_to_ints("B test", 4) + [0, 2, 1, 0, 0]])
        st.add_table(
            "ELNF",
            1,
            9,
            [
                [1] + ascii_to_ints("P1", 4) + [float_to_int(1.0), 0, 0, float_to_int(-10.0)],
                [2] + ascii_to_ints("P2", 4) + [0, float_to_int(1.0), 0, float_to_int(-20.0)],
                [3] + ascii_to_ints("P3", 4) + [0, 0, float_to_int(1.0), float_to_int(-30.0)],
            ],
        )
        st.add_table("EVLF", 1, 5, [[1, 1, 1, 1, 1], [2, 1, 2, 2, 1], [3, 1, 3, 3, 1]])
        st.add_table("ECRP", 1, 6, [[1, 1, 1, 1, 2, 3]])
        solver = EcalVolumeSolver(st, 1)
        self.assertTrue(solver.available)
        self.assertAlmostEqual(solver.tilt_rad, -0.0327, places=4)
        c = solver.corners("B test", 2)
        self.assertAlmostEqual(c[1][0], 10.0, places=4)
        self.assertAlmostEqual(c[1][1], 20.0, places=4)
        self.assertAlmostEqual(c[1][2], 30.0, places=4)


class TestEndToEndTier1Conversion(unittest.TestCase):
    def test_synthetic_aleph_tier1_conversion_and_validation(self) -> None:
        store = _build_synthetic_aleph_store()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "mini_aleph.sqlite"
            stats = convert_aleph_to_db(store, db_path, period=200000)

            self.assertEqual(stats.period, 200000)
            self.assertEqual(stats.subsystems_built, ["BP", "VD", "IT", "TP", "SI", "CO", "QU"])
            self.assertEqual(stats.vdet_faces_placed, 2)
            self.assertEqual(stats.scal_layers_placed, 12)
            self.assertEqual(stats.sensitive_volumes, 4)  # VWSS, ITC, TPHF, SSIL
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
                        "TPHF": ("TP", "tracker"),
                        "SSIL": ("SI", "calorimeter"),
                    },
                )
                bf = conn.execute("SELECT bz, r_max_mm FROM magnetic_fields").fetchone()
                self.assertAlmostEqual(bf["bz"], 1.5)
                self.assertAlmostEqual(bf["r_max_mm"], 2647.0, places=2)

    def test_hcal_and_lcal_builders_on_synthetic_banks(self) -> None:
        store = _build_synthetic_aleph_store()

        # Add minimal HCAL banks (HCAL, HBGE, HEGE, HEND, HBDE, HCOS)
        hcal_r = [0] * 13
        hcal_r[10] = float_to_int(2.2)
        hcal_r[11] = float_to_int(5.0)
        hcal_r[12] = float_to_int(10.0)
        store.add_table("HCAL", 1, 13, [hcal_r])

        hbge_r = [0] * 10
        hbge_r[3] = float_to_int(297.3)
        hbge_r[4] = float_to_int(468.4)
        hbge_r[5] = float_to_int(365.4)
        hbge_r[6] = float_to_int(0.5)
        hbge_r[7] = float_to_int(298.9)
        hbge_r[8] = float_to_int(0.0)
        store.add_table("HBGE", 1, 10, [hbge_r])

        hege_r = [0] * 12
        hege_r[3] = float_to_int(315.0)
        hege_r[4] = float_to_int(365.4)
        hege_r[5] = float_to_int(365.4)
        hege_r[6] = float_to_int(483.4)
        hege_r[7] = float_to_int(45.0)
        hege_r[8] = float_to_int(45.0)
        hege_r[9] = float_to_int(210.0)
        hege_r[10] = float_to_int(435.0)
        store.add_table("HEGE", 1, 12, [hege_r])

        hend_r = [0] * 17
        hend_r[15] = 7
        hend_r[16] = 15
        store.add_table("HEND", 1, 17, [hend_r])

        hbde_r = [0] * 129
        hbde_r[3], hbde_r[4] = float_to_int(13.0), float_to_int(33.0)
        hbde_r[5], hbde_r[6] = float_to_int(13.0), float_to_int(6.0)
        hbde_r[7], hbde_r[8] = float_to_int(1.0), float_to_int(1.0)
        store.add_table("HBDE", 1, 129, [hbde_r])

        hcos_r = [0] * 10
        hcos_r[1] = float_to_int(1.4)
        store.add_table("HCOS", 321, 10, [hcos_r])

        # Add minimal LCAL banks (LCAL, LMTY, LSCO, LALI)
        lcal_r = [0] * 41
        lcal_r[4] = 2
        lcal_r[6] = float_to_int(10.0)
        lcal_r[7] = float_to_int(52.0)
        lcal_r[8] = float_to_int(45.3)
        lcal_r[9] = float_to_int(0.5)
        lcal_r[10] = float_to_int(0.5)
        lcal_r[11] = float_to_int(0.5)
        lcal_r[12] = float_to_int(0.5)
        lcal_r[13] = float_to_int(0.4)
        lcal_r[14] = float_to_int(0.6)
        lcal_r[15] = float_to_int(3.7)
        lcal_r[16] = float_to_int(0.15)
        lcal_r[17] = float_to_int(10.5)
        lcal_r[18] = float_to_int(-1.0)
        lcal_r[19] = float_to_int(1.0)
        lcal_r[20] = float_to_int(12.0)
        lcal_r[21] = float_to_int(48.0)
        lcal_r[22] = float_to_int(0.5)
        lcal_r[23] = float_to_int(1.0)
        lcal_r[24] = float_to_int(1.0)
        lcal_r[25] = float_to_int(0.1)
        lcal_r[26] = float_to_int(1.0)
        lcal_r[27] = float_to_int(1.0)
        lcal_r[28] = float_to_int(0.1)
        lcal_r[29], lcal_r[30], lcal_r[31] = float_to_int(2.0), float_to_int(20.0), float_to_int(1.0)
        lcal_r[32], lcal_r[33], lcal_r[34] = float_to_int(2.0), float_to_int(20.0), float_to_int(1.0)
        lcal_r[35], lcal_r[36] = float_to_int(0.0), float_to_int(25.0)
        lcal_r[38], lcal_r[39] = float_to_int(0.0), float_to_int(25.0)
        store.add_table("LCAL", 7, 41, [lcal_r])

        lmty_r = [0] * 30
        lmty_r[13] = float_to_int(3.7)
        lmty_r[15] = float_to_int(2.0)
        lmty_r[17] = float_to_int(8.0)
        lmty_r[18] = float_to_int(16.0)
        lmty_r[19] = float_to_int(12.0)
        lmty_r[25] = float_to_int(1.0)
        lmty_r[26] = float_to_int(1.0)
        lmty_r[27] = float_to_int(0.8)
        lmty_r[28] = float_to_int(20.0)
        lmty_r[29] = float_to_int(15.0)
        store.add_table("LMTY", 1, 30, [lmty_r])

        lsco_rows = []
        for z_sign in (262.0, -262.0):
            r = [0] * 13
            r[7] = float_to_int(z_sign)
            lsco_rows.append(r)
        store.add_table("LSCO", 1, 13, lsco_rows)
        store.add_table("LALI", 53000, 15, [[0] * 15 for _ in range(4)])

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "aleph_p3.sqlite"
            stats = convert_aleph_to_db(store, db_path, period=200000)
            self.assertIn("HC", stats.subsystems_built)
            self.assertIn("LC", stats.subsystems_built)

            with LepacyDatabase.open(db_path, read_only=True) as db:
                rep = validate_database(db)
                self.assertTrue(rep.ok, f"Validation errors: {rep.errors}")

            with sqlite3.connect(db_path) as conn:
                subs_sens = {
                    r[0]
                    for r in conn.execute("SELECT DISTINCT subsystem FROM logical_volumes WHERE is_sensitive=1")
                }
                self.assertTrue({"VD", "IT", "TP", "SI", "LC", "HC"}.issubset(subs_sens))


if __name__ == "__main__":
    unittest.main()
