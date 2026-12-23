"""Self-contained unit tests for OPAL ZEBRA FZ reader and ``gopal2db`` converter (no CVMFS required)."""

from __future__ import annotations

import math
import sqlite3
import struct
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
for extra in (REPO_ROOT / "experiments" / "opal" / "tools", REPO_ROOT / "common" / "python"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from gopal2db.converter import convert_opal_to_db
from gopal2db.geant3_zebra import decode_geant3_geometry, lower_geant3_zebra_shape
from gopal2db.zebra_fz import (
    ZEBRA_EXCHANGE_MAGIC_0,
    ZEBRA_EXCHANGE_MAGIC_1,
    ZEBRA_EXCHANGE_MAGIC_2,
    ZEBRA_EXCHANGE_MAGIC_3,
    ZEBRA_PILOT_CHECK_FLOAT,
    float_to_word,
    load_zebra_fz,
    str_to_word,
)
from lepacy_db.database import LepacyDatabase
from lepacy_db.validate import validate_database


class _SyntheticZebraBuilder:
    """Build a contiguous in-memory ZEBRA bank segment with exact GEANT3 pointers."""

    def __init__(self, base_addr: int = 0x10000) -> None:
        self.base_addr = base_addr
        self.words: list[int] = []

    def add_bank(
        self,
        idh: str,
        links: list[int],
        data: list[int],
        *,
        idn: int = 1,
    ) -> int:
        nl = len(links)
        nd = len(data)
        # Links sit at [L - nl .. L - 1] with link 1 at L - 1, link nl at L - nl
        for j in range(nl, 0, -1):
            self.words.append(links[j - 1])
        addr = self.base_addr + len(self.words)
        # 9-word header: l_next, l_up, l_orig, idn, idh, nl, ns, nd, status
        self.words.extend([0, 0, 0, idn, str_to_word(idh), nl, nl, nd, 0])
        self.words.extend(data)
        return addr

    def finish(self, lentry: int) -> tuple[list[int], list[int], int]:
        tab = [self.base_addr, self.base_addr + len(self.words)]
        return self.words, tab, lentry


def _str5(text: str) -> list[int]:
    padded = text.encode("latin1")[:20].ljust(20, b" ")
    return [struct.unpack(">I", padded[4 * i : 4 * (i + 1)])[0] for i in range(5)]


def _build_synthetic_opal_structures() -> list[tuple[int, list[int], list[int], int]]:
    """Create minimal synthetic JMATE, JTMED, JROTM, JVOLUM, and JSET ZEBRA structures."""
    # 1. JMATE (key 2): AIR (15), SILICON (14), LEAD GLASS mixture (22)
    bm = _SyntheticZebraBuilder(0x20000)
    air_addr = bm.add_bank(
        "MATE",
        [0] * 5,
        _str5("AIR") + [float_to_word(x) for x in (14.61, 7.3, 0.001205, 30420.0, 74500.0, 1.0)],
        idn=15,
    )
    si_addr = bm.add_bank(
        "MATE",
        [0] * 5,
        _str5("SILICON") + [float_to_word(x) for x in (28.09, 14.0, 2.33, 9.36, 45.5, 1.0)],
        idn=14,
    )
    mix_data = bm.add_bank(
        "MAMI",
        [],
        [float_to_word(x) for x in (207.19, 16.0, 82.0, 8.0, 0.7, 0.3, 1.0, 1.0)],
    )
    pbgl_addr = bm.add_bank(
        "MATE",
        [0, 0, 0, 0, mix_data],
        _str5("LEAD GLASS") + [float_to_word(x) for x in (150.0, 60.0, 5.52, 1.51, 30.6, 2.0)],
        idn=22,
    )
    mlinks = [0] * 22
    mlinks[13] = si_addr
    mlinks[14] = air_addr
    mlinks[21] = pbgl_addr
    jm_top = bm.add_bank("MATE", mlinks, [])

    # 2. JTMED (key 3): 1=AIR, 2=SI, 3=EB
    bt = _SyntheticZebraBuilder(0x30000)
    t1 = bt.add_bank(
        "TMED", [], _str5("OPAL AIR") + [float_to_word(x) for x in (15, 0, 2, 4.35, 10.0, 100.0, 0.1, 0.1, 0.1)], idn=1
    )
    t2 = bt.add_bank(
        "TMED", [], _str5("SI DET") + [float_to_word(x) for x in (14, 1, 2, 4.35, 10.0, 1.0, 0.1, 0.01, 0.01)], idn=2
    )
    t3 = bt.add_bank(
        "TMED", [], _str5("EB GLASS") + [float_to_word(x) for x in (22, 1, 0, 0.0, 10.0, 10.0, 0.1, 0.01, 0.01)], idn=3
    )
    jt_top = bt.add_bank("TMED", [t1, t2, t3], [])

    # 3. JROTM (key 5): 1=180 deg Y, 2=Z reflection (det=-1)
    br = _SyntheticZebraBuilder(0x40000)
    r1 = br.add_bank("ROTM", [], [float_to_word(x) for x in (-1, 0, 0, 0, 1, 0, 0, 0, -1, 52)], idn=1)
    r2 = br.add_bank("ROTM", [], [float_to_word(x) for x in (1, 0, 0, 0, 1, 0, 0, 0, -1, 54)], idn=2)
    jr_top = br.add_bank("ROTM", [r1, r2], [])

    # 4. JVOLUM (key 4):
    #   1: OPAL (BOX 700x700x900) -> BRL- (pos), HB (pos), MB (pos)
    #   2: BRL- (TUBE 0..330, dz=430) -> SIDE (GSPOSP x2 with reflection!), CVSC (GTRA), EB (TUBE divided in phi)
    #   3: SIDE (BOX npar=0, GSPOSP 1.65x0.0125x3.0) [SI sensitive]
    #   4: CVSC (GTRA twist=-10 deg) [CV sensitive]
    #   5: EB (TUBE 245..327, dz=390) -> divided 4x in phi into EBLG
    #   6: EBLG (TUBS npar=0 from division) [EB sensitive]
    #   7: HB (PGON 338..458, dz=400, 12 sides) -> HBA1 (PARA)
    #   8: HBA1 (PARA) [HB sensitive]
    #   9: MB (TUBE 463..685, dz=500) -> MBCH (BOX)
    #  10: MBCH (BOX) [MB sensitive]
    bv = _SyntheticZebraBuilder(0x50000)

    def _vol_bank(ish: int, nin: int, tmed: int, pars: list[float], links: list[int]) -> int:
        data = [float_to_word(x) for x in (0, ish, nin, tmed, len(pars), 0)] + [float_to_word(x) for x in pars]
        return bv.add_bank("VOLU", links, data)

    def _pos_bank(cidx: int, nr: int, irot: int, x: float, y: float, z: float, ov: list[float] | None = None) -> int:
        data = [float_to_word(v) for v in (0, cidx, nr, irot, x, y, z, 1)]
        if ov is not None:
            data.append(float_to_word(len(ov)))
            data.extend(float_to_word(v) for v in ov)
        return bv.add_bank("POS ", [], data)

    def _div_bank(iaxis: int, cidx: int, ndiv: int, c0: float, step: float) -> int:
        return bv.add_bank("DIV ", [], [float_to_word(v) for v in (iaxis, cidx, ndiv, c0, step)])

    v3_side = _vol_bank(1, 0, 2, [], [])
    v4_cvsc = _vol_bank(
        28, 0, 2, [50.0, 4.0, 0.0, -10.0, 2.0, 1.5, 1.9, 0.0, 2.0, 1.5, 1.9, 0.0], []
    )
    v6_eblg = _vol_bank(6, 0, 3, [], [])
    div_eb = _div_bank(2, 6, 4, 0.0, 90.0)
    v5_eb = _vol_bank(5, -1, 1, [245.0, 327.0, 390.0], [div_eb])

    v8_hba1 = _vol_bank(10, 0, 3, [5.0, 20.0, 100.0, 0.0, 0.0, 0.2], [])
    pos_hba1 = _pos_bank(8, 1, 0, 390.0, 0.0, 0.0)
    v7_hb = _vol_bank(11, 1, 1, [0.0, 360.0, 12.0, 2.0, -400.0, 338.0, 458.0, 400.0, 338.0, 458.0], [pos_hba1])

    v10_mbch = _vol_bank(1, 0, 2, [50.0, 5.0, 200.0], [])
    pos_mbch = _pos_bank(10, 1, 0, 0.0, 520.0, 0.0)
    v9_mb = _vol_bank(5, 1, 1, [463.0, 685.0, 500.0], [pos_mbch])

    p_si1 = _pos_bank(3, 1, 0, 6.5, 0.0, 10.0, [1.65, 0.0125, 3.0])
    p_si2 = _pos_bank(3, 2, 2, 6.5, 0.0, -10.0, [1.65, 0.0125, 3.0])  # uses Z reflection!
    p_cv = _pos_bank(4, 1, 0, 15.0, 0.0, 0.0)
    p_eb = _pos_bank(5, 1, 0, 0.0, 0.0, 0.0)
    v2_brl = _vol_bank(5, 4, 1, [0.0, 330.0, 430.0], [p_si1, p_si2, p_cv, p_eb])

    p_brl = _pos_bank(2, 1, 0, 0.0, 0.0, 0.0)
    p_hb = _pos_bank(7, 1, 0, 0.0, 0.0, 0.0)
    p_mb = _pos_bank(9, 1, 0, 0.0, 0.0, 0.0)
    v1_opal = _vol_bank(1, 3, 1, [700.0, 700.0, 900.0], [p_brl, p_hb, p_mb])

    vnames = ["OPAL", "BRL-", "SIDE", "CVSC", "EB  ", "EBLG", "HB  ", "HBA1", "MB  ", "MBCH"]
    jv_top = bv.add_bank(
        "VOLU",
        [v1_opal, v2_brl, v3_side, v4_cvsc, v5_eb, v6_eblg, v7_hb, v8_hba1, v9_mb, v10_mbch],
        [str_to_word(n) for n in vnames],
    )

    # 5. JSET (key 6): SI, CV, EB, HB, MB
    bs = _SyntheticZebraBuilder(0x60000)
    s_si = bs.add_bank("SETS", [], [str_to_word("SIDE")])
    s_cv = bs.add_bank("SETS", [], [str_to_word("CVSC")])
    s_eb = bs.add_bank("SETS", [], [str_to_word("EBLG")])
    s_hb = bs.add_bank("SETS", [], [str_to_word("HBA1")])
    s_mb = bs.add_bank("SETS", [], [str_to_word("MBCH")])
    js_top = bs.add_bank(
        "SETS",
        [s_si, s_cv, s_eb, s_hb, s_mb],
        [str_to_word(s) for s in ("SI  ", "CV  ", "EB  ", "HB  ", "MB  ")],
    )

    return [
        (2, *bm.finish(jm_top)),
        (3, *bt.finish(jt_top)),
        (5, *br.finish(jr_top)),
        (4, *bv.finish(jv_top)),
        (6, *bs.finish(js_top)),
    ]


def write_synthetic_fxinit(path: Path, lrec: int = 900) -> None:
    """Write a valid big-endian ZEBRA FZ Exchange-mode `.fxinit` file."""
    structs = _build_synthetic_opal_structures()
    stream: list[int] = []
    for idx, (key, bk, tab, lentry) in enumerate(structs):
        uh = [2, key]
        pilot = [ZEBRA_PILOT_CHECK_FLOAT, 0x93A8, 0, 0, 0, 0, len(tab), len(bk), lentry, len(uh)] + uh + tab + bk
        lr_type = 2 if idx == 0 else 3
        stream.extend([len(pilot), lr_type])
        stream.extend(pilot)
    stream.extend([4, 1, 0xFFFFFFFF, 0, 0, 0])

    # Pack into steering + fast blocks of length lrec
    out_words: list[int] = []
    payload_first = lrec - 8
    first_chunk = stream[:payload_first]
    rem = stream[payload_first:]
    if len(first_chunk) < payload_first:
        first_chunk.extend([0] * (payload_first - len(first_chunk)))
    n_fast = (len(rem) + lrec - 1) // lrec
    hdr = [
        ZEBRA_EXCHANGE_MAGIC_0,
        ZEBRA_EXCHANGE_MAGIC_1,
        ZEBRA_EXCHANGE_MAGIC_2,
        ZEBRA_EXCHANGE_MAGIC_3,
        lrec,
        0,
        8,
        n_fast,
    ]
    out_words.extend(hdr)
    out_words.extend(first_chunk)
    for k in range(n_fast):
        chunk = rem[k * lrec : (k + 1) * lrec]
        if len(chunk) < lrec:
            chunk.extend([0] * (lrec - len(chunk)))
        out_words.extend(chunk)
    path.write_bytes(struct.pack(f">{len(out_words)}I", *out_words))


def write_synthetic_fzinit(path: Path) -> None:
    """Write a valid big-endian ZEBRA FZ Native-mode `.fzinit` file."""
    structs = _build_synthetic_opal_structures()
    buf = bytearray()

    def _emit_frec(words: list[int]) -> None:
        recl = len(words) * 4
        buf.extend(struct.pack(">I", recl))
        buf.extend(struct.pack(f">{len(words)}I", *words))
        buf.extend(struct.pack(">I", recl))

    for idx, (key, bk, tab, lentry) in enumerate(structs):
        uh = [2, key]
        lr_type = 2 if idx == 0 else 3
        # Emit relocation table in a separate type-4 record (matching real fullg*.fzinit)
        pilot = [0, lr_type, ZEBRA_PILOT_CHECK_FLOAT, 0x927C, 0, 0, 0, 0, len(tab), len(bk), lentry, len(uh)] + uh
        pilot[0] = len(pilot) - 2
        _emit_frec(pilot)
        _emit_frec([len(tab), 4] + tab)
        # Split bank words across a type-7 intermediate chunk and a type-8 final chunk
        mid = max(1, len(bk) // 2)
        _emit_frec([mid, 7] + bk[:mid])
        _emit_frec([len(bk) - mid, 8] + bk[mid:])

    path.write_bytes(bytes(buf))


class TestGopal2Db(unittest.TestCase):
    def test_exchange_and_native_modes_convert_and_validate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            fx_path = td_path / "fullg142.fxinit"
            fz_path = td_path / "fullg134.fzinit"
            write_synthetic_fxinit(fx_path)
            write_synthetic_fzinit(fz_path)

            for src, expected_tag in ((fx_path, "opal_fullg142"), (fz_path, "opal_fullg134")):
                db_path = td_path / f"{expected_tag}.sqlite"
                summary = convert_opal_to_db(src, db_path)
                self.assertEqual(summary.tag, expected_tag)
                self.assertEqual(summary.materials, 3)
                self.assertEqual(summary.tracking_media, 3)
                self.assertEqual(summary.sensitive_volumes, 5)
                self.assertEqual(summary.magnetic_fields, 1)

                with LepacyDatabase.open(db_path) as db:
                    report = validate_database(db)
                    self.assertTrue(report.ok, f"Validation errors for {src.name}: {report.errors}")

                con = sqlite3.connect(db_path)
                sens_subs = {
                    r[0]: r[1]
                    for r in con.execute(
                        "SELECT subsystem, sensitive_type FROM logical_volumes WHERE is_sensitive = 1"
                    )
                }
                self.assertEqual(
                    sens_subs,
                    {"SI": "tracker", "CV": "tracker", "EB": "calorimeter", "HB": "calorimeter", "MB": "tracker"},
                )
                shapes = {r[0] for r in con.execute("SELECT shape_type FROM solids")}
                self.assertTrue({"box", "tube", "trap", "arb8", "polyhedra"}.issubset(shapes))
                # Verify phi division created 4 EBLG placements
                eb_div_count = con.execute(
                    "SELECT COUNT(*) FROM placements WHERE name LIKE 'EBLG_%'"
                ).fetchone()[0]
                self.assertEqual(eb_div_count, 4)
                # Verify Z reflection matrix preserved det = -1
                det_neg = con.execute(
                    "SELECT COUNT(*) FROM placements WHERE r22 < -0.5 AND r00 > 0.5 AND r11 > 0.5"
                ).fetchone()[0]
                self.assertEqual(det_neg, 1)
                con.close()

    def test_trap_para_gtra_lowering(self) -> None:
        # TRAP with internal tangents
        st, sp = lower_geant3_zebra_shape(4, [10.0, 0.0, math.tan(math.radians(15.0)), 5.0, 2.0, 3.0, 0.0, 6.0, 2.5, 3.5, 0.0])
        self.assertEqual(st, "trap")
        self.assertAlmostEqual(sp["dz"], 100.0)
        self.assertAlmostEqual(sp["theta"], math.radians(15.0), places=5)
        self.assertAlmostEqual(sp["phi"], math.pi / 2.0, places=5)

        # PARA -> trap
        st, sp = lower_geant3_zebra_shape(10, [2.0, 3.0, 4.0, math.tan(math.radians(10.0)), 0.0, 0.0])
        self.assertEqual(st, "trap")
        self.assertAlmostEqual(sp["bl1"], 20.0)
        self.assertAlmostEqual(sp["h1"], 30.0)
        self.assertAlmostEqual(sp["alpha1"], math.radians(10.0), places=5)

        # GTRA -> arb8 with 8 twisted vertices
        st, sp = lower_geant3_zebra_shape(28, [50.0, 0.0, 0.0, -10.0, 2.0, 1.5, 1.5, 0.0, 2.0, 1.5, 1.5, 0.0])
        self.assertEqual(st, "arb8")
        self.assertAlmostEqual(sp["dz"], 500.0)
        self.assertEqual(len(sp["vertices"]), 8)


if __name__ == "__main__":
    unittest.main()
