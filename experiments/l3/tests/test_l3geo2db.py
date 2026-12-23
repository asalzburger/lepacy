"""Self-contained unit tests for L3 ZEBRA RZ reader and ``l3geo2db`` builder (no EOS required)."""

from __future__ import annotations

import math
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
for extra in (REPO_ROOT / "experiments" / "l3" / "tools", REPO_ROOT / "common" / "python"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from l3geo2db.cli import main as cli_main
from l3geo2db.converter import build_l3_db
from l3geo2db.dbl3_rz import (
    RZFile,
    decode_rz_name,
    encode_rz_name,
    extract_l3_dbl3,
)
from lepacy_db.database import LepacyDatabase
from lepacy_db.validate import validate_database


# ---------------------------------------------------------------------------
# Synthetic CERNLIB ZEBRA RZ Exchange-Mode Binary Fixture Writer
# ---------------------------------------------------------------------------


class _SyntheticRZWriter:
    """Minimal CERNLIB ZEBRA RZ Exchange-mode writer for self-contained unit tests."""

    def __init__(self, lrec: int = 1024) -> None:
        self.lrec = lrec
        self._records: dict[int, list[int]] = {1: [0] * lrec}
        self._records[1][1] = 4
        self._next_rec = 2

    def _alloc_rec(self) -> int:
        r = self._next_rec
        self._next_rec += 1
        self._records[r] = [0] * self.lrec
        return r

    def write_bank_data(self, bank_id: str, floats: list[float], *, start_ip1: int = 1) -> tuple[int, int, int, int]:
        """Write a ZEBRA d/s bank payload, spanning into a continuation record if needed.

        Returns ``(irec, ip1, irec2, nwords)``.
        """
        idh_word = struct.unpack(">I", bank_id.ljust(4, " ")[:4].encode("ascii"))[0]
        nd = len(floats)
        float_words = list(struct.unpack(f">{nd}I", struct.pack(f">{nd}f", *floats))) if nd else []
        # Minimal 15-word ZEBRA d/s header matching real CERN DBL3 banks (IDH at index 10)
        header = [0] * 10 + [idh_word, 0, 0, nd, 0]
        payload = header + float_words
        nwords = len(payload)

        irec = self._alloc_rec()
        pos = start_ip1 - 1
        take = min(nwords, self.lrec - pos)
        self._records[irec][pos : pos + take] = payload[:take]
        rem = nwords - take
        offset = take
        irec2 = 0
        while rem > 0:
            nxt = self._alloc_rec()
            if irec2 == 0:
                irec2 = nxt
            take = min(rem, self.lrec)
            self._records[nxt][:take] = payload[offset : offset + take]
            offset += take
            rem -= take
        return irec, start_ip1, irec2, nwords

    def write_dir(
        self,
        name: str,
        *,
        recno: int | None = None,
        subdirs: list[tuple[str, int]] | None = None,
        objects: list[tuple[int, int, int, int]] | None = None,
        nwkey: int = 7,
    ) -> int:
        """Write a single-record RZ directory with optional subdirs and keyed objects."""
        r = recno if recno is not None else self._alloc_rec()
        if r not in self._records:
            self._records[r] = [0] * self.lrec
        w = self._records[r]
        subdirs = subdirs or []
        objects = objects or []

        w[0:4] = list(encode_rz_name(name))
        w[22] = len(subdirs)
        ld = 48
        w[ld - 1] = 1
        w[ld] = r
        lf = ld + 2
        ls = lf
        for idx, (sname, srec) in enumerate(subdirs):
            off = (ls - 1) + idx * 7
            w[off : off + 4] = list(encode_rz_name(sname))
            w[off + 4] = len(sname)
            w[off + 5] = (1 << 18) | (srec & 0x3FFFF)
            w[off + 6] = 0
        lk = ls + len(subdirs) * 7
        lr = self.lrec
        le = lr + 1 - 4 * len(objects)
        if not objects:
            le = lr
        lc = lk + len(objects) * (nwkey + 1)

        w[23:30] = [ld, lf, ls, lk, lc, le, lr]
        w[30] = len(objects)
        w[31] = nwkey

        for kidx, (irec, ip1, irec2, nwords) in enumerate(objects):
            cyc_ptr = lr - 3 - 4 * kidx
            koff = (lk - 1) + kidx * (nwkey + 1)
            w[koff] = cyc_ptr
            w[koff + 1] = kidx + 1
            coff = cyc_ptr - 1
            w[coff] = (irec2 & 0xFFFF) << 16
            w[coff + 1] = 0
            w[coff + 2] = ((irec & 0xFFFF) << 16) | (ip1 & 0xFFFF)
            w[coff + 3] = (1 << 20) | (nwords & 0xFFFFF)

        return r

    def save(self, path: Path) -> None:
        max_rec = max(self._records)
        with path.open("wb") as fp:
            for r in range(1, max_rec + 1):
                words = self._records.get(r, [0] * self.lrec)
                fp.write(struct.pack(f">{self.lrec}I", *words))


def _write_synthetic_l3_dbl3_dir(root: Path) -> None:
    """Create a complete synthetic L3 DBL3 year directory testing every extractor."""
    root.mkdir(parents=True, exist_ok=True)

    # 1) ecal (BGO barrel/endcap + EGAP with a cross-record continuation bank!)
    ec = _SyntheticRZWriter()
    top = ec._alloc_rec()  # rec 2
    r_fn = [0.0, 0.0] + [524.0 + i * 10.0 for i in range(24)]
    r_bn = [0.0, 0.0] + [764.0 + i * 10.0 for i in range(24)]
    r_fp = [0.0, 0.0] + [525.0 + i * 10.0 for i in range(24)]
    r_bp = [0.0, 0.0] + [765.0 + i * 10.0 for i in range(24)]
    r_ec = [0.0, 0.0] + [790.0 - i * 9.0 for i in range(17)]
    th_n = [0.0, 0.0] + [1.59 + i * 0.034 for i in range(24)]
    th_p = [0.0, 0.0] + [1.55 - i * 0.034 for i in range(24)]
    th_ec = [0.0, 0.0] + [0.72 - i * 0.031 for i in range(17)]

    d_rad = ec.write_dir(
        "RADIUS",
        objects=[
            ec.write_bank_data("BASE", r_fn),
            ec.write_bank_data("BASE", r_bn),
            ec.write_bank_data("BASE", r_fp),
            ec.write_bank_data("BASE", r_bp),
            ec.write_bank_data("BASE", r_ec),
            ec.write_bank_data("BASE", r_ec),
        ],
    )
    d_th = ec.write_dir(
        "THETA",
        objects=[
            ec.write_bank_data("BASE", th_n),
            ec.write_bank_data("BASE", th_n),
            ec.write_bank_data("BASE", th_p),
            ec.write_bank_data("BASE", th_p),
            ec.write_bank_data("BASE", th_ec),
            ec.write_bank_data("BASE", th_ec),
        ],
    )
    d_pos = ec.write_dir("POSITION", subdirs=[("RADIUS", d_rad), ("THETA", d_th)])
    d_phys = ec.write_dir("PHYSICAL_CONS", subdirs=[("POSITION", d_pos)])
    # EGAP bank starting near end of record (ip1 = 910) to test cross-record continuation!
    egap_vals = [942.5, 0.696, 1.56] * 96
    d_eg_geom = ec.write_dir("GEOM", objects=[ec.write_bank_data("AMP", egap_vals, start_ip1=910)])
    d_eg = ec.write_dir("EGAP", subdirs=[("GEOM", d_eg_geom)])
    ec.write_dir("DBEC", recno=top, subdirs=[("PHYSICAL_CONS", d_phys), ("EGAP", d_eg)])
    ec.save(root / "ecal")

    # 2) hcal (RINGGEOM + BARPOS)
    hc = _SyntheticRZWriter()
    top = hc._alloc_rec()
    ring_floats = [0.0, 0.0]
    custom_z = [-2105.0, -1578.0, -1050.0, -525.0, 1.5, 528.0, 1054.0, 1580.0, 2107.0]
    for zv in custom_z:
        ring_floats.extend([-1.0, -0.5, zv, 0.0, -0.001, 0.0])
    d_rg = hc.write_dir("RINGGEOM", objects=[hc.write_bank_data("BASE", ring_floats)])
    d_bp = hc.write_dir("BARPOS", objects=[hc.write_bank_data("BASE", [0.0, 0.0, -1.5, -0.7, 2.4])])
    d_hg = hc.write_dir("HCBGEOM", subdirs=[("RINGGEOM", d_rg), ("BARPOS", d_bp)])
    d_hb = hc.write_dir("HCBAR", subdirs=[("HCBGEOM", d_hg)])
    hc.write_dir("DBHC", recno=top, subdirs=[("HCBAR", d_hb)])
    hc.save(root / "hcal")

    # 3) much (YCHAMBER + FB/GEOCHAM/1)
    mu = _SyntheticRZWriter()
    top = mu._alloc_rec()
    yc = (
        [2731.5, 2731.5, 3757.5, 3757.5, 3757.5, 3757.5, 5226.5, 5226.5, 5226.5, 5226.5] * 2
        + [-812.0, 812.0, -1319.5, -101.5, 101.5, 1319.5, -1928.5, -101.5, 101.5, 1928.5] * 2
    )
    d_yc = mu.write_dir("YCHAMBER", objects=[mu.write_bank_data("BUFF", yc)])
    d_ys = mu.write_dir("YSURVEY", subdirs=[("YCHAMBER", d_yc)])
    d_sv = mu.write_dir("SURVEY", subdirs=[("YSURVEY", d_ys)])
    fb_vals = [0.0] * 26
    fb_vals[16] = 1385.0
    fb_vals[19] = 2990.0
    d_fb1 = mu.write_dir("1", objects=[mu.write_bank_data("BASE", fb_vals)])
    d_fbg = mu.write_dir("GEOCHAM", subdirs=[("1", d_fb1)])
    d_fb = mu.write_dir("FB", subdirs=[("GEOCHAM", d_fbg)])
    d_co = mu.write_dir("CONSTANT", subdirs=[("SURVEY", d_sv), ("FB", d_fb)])
    mu.write_dir("DBMU", recno=top, subdirs=[("CONSTANT", d_co)])
    mu.save(root / "much")

    # 4) vsmd (ALPAR/1)
    vs = _SyntheticRZWriter()
    top = vs._alloc_rec()
    d_ap1 = vs.write_dir("1", objects=[vs.write_bank_data("APAR", [0.25, -0.50, -1.25, -0.001, -0.0005, 0.003])])
    d_ap = vs.write_dir("ALPAR", subdirs=[("1", d_ap1)])
    d_al = vs.write_dir("ALIGNMENT", subdirs=[("ALPAR", d_ap)])
    vs.write_dir("DBVS", recno=top, subdirs=[("ALIGNMENT", d_al)])
    vs.save(root / "vsmd")

    # 5) flum (SILICON/GEOMETRY/1 + BGO/SURVEY/1)
    fl = _SyntheticRZWriter()
    top = fl._alloc_rec()
    d_sg1 = fl.write_dir("1", objects=[fl.write_bank_data("DATA", [2695.0, 40.0, 5.95, 11.25, 18.75, 3.75])])
    d_sg = fl.write_dir("GEOMETRY", subdirs=[("1", d_sg1)])
    d_sil = fl.write_dir("SILICON", subdirs=[("GEOMETRY", d_sg)])
    bgo_sv = [69.0] + [0.0] * 11 + [-2866.5] + [0.0] * 5
    d_bs1 = fl.write_dir("1", objects=[fl.write_bank_data("DATA", bgo_sv)])
    d_bs = fl.write_dir("SURVEY", subdirs=[("1", d_bs1)])
    d_bgo = fl.write_dir("BGO", subdirs=[("SURVEY", d_bs)])
    fl.write_dir("DBFL", recno=top, subdirs=[("SILICON", d_sil), ("BGO", d_bgo)])
    fl.save(root / "flum")


# ---------------------------------------------------------------------------
# Unit Tests
# ---------------------------------------------------------------------------


class TestL3ZebraRZ(unittest.TestCase):
    def test_rz_name_pack_roundtrip(self) -> None:
        for name in ("DBEC", "HCBGEOM", "PHYSICAL_CONS", "Z*CHAMBER", "RING1", "1"):
            words = encode_rz_name(name)
            self.assertEqual(decode_rz_name(words), name)

    def test_synthetic_rz_extract_and_continuation_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dbl3_root = Path(tmp) / "99"
            _write_synthetic_l3_dbl3_dir(dbl3_root)

            # Verify RZFile walk + cross-record continuation bank in ecal/EGAP/GEOM
            with RZFile(dbl3_root / "ecal") as rz:
                dirs = dict(rz.walk())
                self.assertIn("/DBEC/EGAP/GEOM", dirs)
                bank = rz.read_bank(dirs["/DBEC/EGAP/GEOM"], 0)
                self.assertEqual(bank.bank_id, "AMP")
                self.assertEqual(bank.nd, 288)
                flts = bank.as_floats()
                self.assertAlmostEqual(flts[0], 942.5, places=3)
                self.assertAlmostEqual(flts[-3], 942.5, places=3)

            params = extract_l3_dbl3(dbl3_root)
            self.assertEqual(params.source_mode, "dbl3_eos")
            self.assertEqual(params.dbl3_year, "99")
            self.assertGreaterEqual(len(params.banks_loaded), 9)
            self.assertAlmostEqual(params.bgo_barrel_r_front_neg[0], 524.0, places=3)
            self.assertAlmostEqual(params.egap_r_mm, 942.5, places=3)
            self.assertAlmostEqual(params.hcal_ring_z_mm[0], -2105.0, places=3)
            self.assertAlmostEqual(params.mub_r_mi_mm, 2731.5, places=2)
            self.assertAlmostEqual(params.mub_r_mm_mm, 3757.5, places=2)
            self.assertAlmostEqual(params.mub_r_mo_mm, 5226.5, places=2)
            self.assertAlmostEqual(params.muf_r_in_mm, 1385.0, places=2)
            self.assertAlmostEqual(params.smd_alignment_6dof[0], 0.25, places=4)
            self.assertAlmostEqual(params.slum_z_mm, 2695.0, places=2)
            self.assertAlmostEqual(params.lumi_z_center_mm, 2866.5, places=2)


class TestL3GeoBuilder(unittest.TestCase):
    def test_parametric_lep2_full_detector(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "l3_lep2.sqlite"
            summary = build_l3_db(db_path, epoch="lep2", validate=True)

            self.assertEqual(summary.epoch_tag, "l3_lep2")
            self.assertEqual(summary.source_mode, "parametric")
            self.assertEqual(summary.n_validation_errors, 0)
            self.assertEqual(summary.n_validation_warnings, 0)

            expected_subsystems = {"BP", "SMD", "TEC", "BGO", "EGAP", "SCNT", "HCAL", "MUFT", "STUB", "MUB", "MAGN", "MUF", "SLUM", "LUMI"}
            self.assertEqual(set(summary.subsystems), expected_subsystems)

            with LepacyDatabase.open(db_path, read_only=True) as db:
                report = validate_database(db)
                self.assertEqual(report.errors, [])
                self.assertEqual(report.warnings, [])

                # Check all 11 active sensitive subsystems have sensitive logical volumes
                sens_subs = {
                    r[0]
                    for r in db.conn.execute(
                        "SELECT DISTINCT subsystem FROM logical_volumes WHERE is_sensitive = 1"
                    ).fetchall()
                }
                self.assertEqual(
                    sens_subs,
                    {"SMD", "TEC", "BGO", "EGAP", "SCNT", "HCAL", "MUFT", "MUB", "MUF", "LUMI", "SLUM"},
                )

                # Check exact L3 crystal & module counts
                n_bgo = db.conn.execute(
                    "SELECT COUNT(*) FROM placements p JOIN logical_volumes lv ON p.child_vol_id = lv.id WHERE lv.subsystem = 'BGO'"
                ).fetchone()[0]
                self.assertEqual(n_bgo, 7680 + 3054)  # 10,734 BGO crystals!

                n_lumi = db.conn.execute(
                    "SELECT COUNT(*) FROM placements p JOIN logical_volumes lv ON p.child_vol_id = lv.id WHERE lv.subsystem = 'LUMI'"
                ).fetchone()[0]
                self.assertEqual(n_lumi, 608)  # 2 x 304 LUMI BGO crystals!

                n_muf = db.conn.execute(
                    "SELECT COUNT(*) FROM placements p JOIN logical_volumes lv ON p.child_vol_id = lv.id WHERE lv.subsystem = 'MUF'"
                ).fetchone()[0]
                self.assertEqual(n_muf, 96)  # 3 layers x 16 sectors x 2 sides!

                # Check 0.50 T solenoid field
                field = db.conn.execute("SELECT field_type, bz, r_max_mm FROM magnetic_fields").fetchone()
                self.assertEqual(field[0], "solenoid_uniform")
                self.assertAlmostEqual(field[1], 0.50, places=6)
                self.assertAlmostEqual(field[2], 5930.0, places=3)

                # Verify EVERY placement rotation is a proper orthogonal rotation (det = +1)
                rows = db.conn.execute(
                    "SELECT name, r00, r01, r02, r10, r11, r12, r20, r21, r22 FROM placements"
                ).fetchall()
                for name, r00, r01, r02, r10, r11, r12, r20, r21, r22 in rows:
                    det = (
                        r00 * (r11 * r22 - r12 * r21)
                        - r01 * (r10 * r22 - r12 * r20)
                        + r02 * (r10 * r21 - r11 * r20)
                    )
                    self.assertAlmostEqual(det, 1.0, places=5, msg=f"Improper rotation on {name}: det={det}")

                # Verify high template deduplication ratio (>50x placements per unique logical volume)
                self.assertGreater(summary.n_placements / summary.n_logical_volumes, 50.0)

    def test_parametric_lep1_and_1994_epochs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            s_lep1 = build_l3_db(Path(tmp) / "l3_lep1.sqlite", epoch="lep1", validate=True)
            self.assertEqual(s_lep1.epoch_tag, "l3_lep1")
            for absent in ("SMD", "EGAP", "MUF", "SLUM"):
                self.assertNotIn(absent, s_lep1.subsystems)

            s_94 = build_l3_db(Path(tmp) / "l3_1994.sqlite", epoch="1994", validate=True)
            self.assertEqual(s_94.epoch_tag, "l3_1994")
            self.assertIn("SMD", s_94.subsystems)
            self.assertIn("SLUM", s_94.subsystems)
            self.assertNotIn("EGAP", s_94.subsystems)
            self.assertNotIn("MUF", s_94.subsystems)

    def test_dbl3_driven_build_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dbl3_root = Path(tmp) / "99"
            _write_synthetic_l3_dbl3_dir(dbl3_root)
            db_path = Path(tmp) / "l3_1999_synth.sqlite"

            rc = cli_main(["build", "--dbl3-dir", str(dbl3_root), "-o", str(db_path), "--validate"])
            self.assertEqual(rc, 0)
            self.assertTrue(db_path.is_file())

            conn = sqlite3.connect(str(db_path))
            tag = conn.execute("SELECT tag FROM epochs").fetchone()[0]
            self.assertEqual(tag, "l3_1999")
            # Confirm synthetic HCAL ring 0 z=-2105.0 made it into placements!
            z0 = conn.execute("SELECT tz FROM placements WHERE name = 'HCAL_BAR_R0_M00'").fetchone()[0]
            self.assertAlmostEqual(z0, -2105.0, places=3)
            # Confirm synthetic MUB MI survey radius 2731.5 made it into placements!
            r_mi = conn.execute("SELECT tz FROM placements WHERE name = 'MUB_MI_P_0'").fetchone()[0]
            self.assertAlmostEqual(r_mi, 2731.5, places=2)
            conn.close()

            rc_ins = cli_main(["inspect", str(dbl3_root)])
            self.assertEqual(rc_ins, 0)


if __name__ == "__main__":
    unittest.main()
