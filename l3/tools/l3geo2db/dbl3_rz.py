"""Pure-Python CERNLIB ZEBRA RZ Exchange-mode reader and L3 DBL3 geometry extractor.

Decodes the authentic CERN L3 DBL3 binary databases preserved on CERN EOS
(``/eos/experiment/l3/castor2015/db/<year>/{ecal,hcal,much,tech,vsmd,flum,scnt}``)
with zero external dependencies.

CERNLIB ZEBRA RZ Exchange-mode binary format (big-endian 32-bit words):
  - Fixed record length ``LREC`` (1024 words = 4096 bytes for all L3 DBL3 files).
  - Record 1: file lock / header record.
  - Record 2: Top Directory (followed by multi-record directory extensions listed
    at 1-based offset ``LD = w[23]``).
  - Every directory bank (top directory or subdirectory) shares the header layout:
      * ``w[0..3]``: 4 words of 6-bit packed directory name (4 chars/word, LSB-first).
      * ``w[22]``: ``NSD`` (number of subdirectories).
      * ``w[23..29]``: 1-based offsets ``LD, LF, LS, LK, LC, LE, LR``.
      * ``w[30]``: ``NKEYS`` (number of keys); ``w[31]``: ``NWKEY`` (words/key).
  - Subdirectory entries at ``[LS..LK)`` are 7 words each; ``entry[5] & 0x3FFFF``
    gives the starting record number of the subdirectory.
  - Key entries at ``[LK..LC)`` are ``(NWKEY + 1)`` words each; word 0 is the
    1-based pointer ``cyc_ptr`` into the cycle table ``[LE..LR]``.
  - Standard 4-word cycle entry ``c[0..3]``:
      * ``irec2  = (c[0] >> 16) & 0xFFFF`` (continuation record if object spans LREC)
      * ``irec   = (c[2] >> 16) & 0xFFFF`` (first data record)
      * ``ip1    = c[2] & 0xFFFF``         (1-based starting word offset in ``irec``)
      * ``icyc   = (c[3] >> 20) & 0xFFF``  (cycle number)
      * ``nwords = c[3] & 0xFFFFF``        (total 32-bit words in ZEBRA d/s payload)
"""

from __future__ import annotations

import math
import statistics
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# 6-bit RZ alphabet mapping (CERNLIB rzdir / rzch):
# 1..26 -> A..Z, 27..36 -> 0..9, 37 -> '_', 38 -> '*', 39 -> '/', 40 -> '+', 41 -> '-', 45 -> ' '
_RZ_CHAR_TABLE: dict[int, str] = {
    0: " ",
    37: "_",
    38: "*",
    39: "/",
    40: "+",
    41: "-",
    45: " ",
}
for _i in range(26):
    _RZ_CHAR_TABLE[1 + _i] = chr(ord("A") + _i)
for _i in range(10):
    _RZ_CHAR_TABLE[27 + _i] = chr(ord("0") + _i)

_CHAR_TO_RZ: dict[str, int] = {v: k for k, v in _RZ_CHAR_TABLE.items() if k != 0}
_CHAR_TO_RZ[" "] = 45


def decode_rz_name(words: tuple[int, ...] | list[int]) -> str:
    """Decode a 4-word 6-bit packed CERNLIB RZ directory name."""
    chars: list[str] = []
    for w in words:
        for shift in (0, 6, 12, 18):
            code = (w >> shift) & 0x3F
            chars.append(_RZ_CHAR_TABLE.get(code, "_"))
    return "".join(chars).strip()


def encode_rz_name(name: str) -> tuple[int, int, int, int]:
    """Encode an ASCII directory name (<= 16 chars) into 4 CERNLIB RZ 6-bit packed words."""
    padded = name.upper()[:16].ljust(16, " ")
    out: list[int] = []
    for wi in range(4):
        w = 0
        for ci in range(4):
            ch = padded[wi * 4 + ci]
            code = _CHAR_TO_RZ.get(ch, 37)
            w |= (code & 0x3F) << (6 * ci)
        out.append(w)
    return (out[0], out[1], out[2], out[3])


@dataclass
class RZDirectory:
    """Parsed CERNLIB ZEBRA RZ directory header, subdirectories, and keys."""

    name: str
    recno: int
    nsd: int
    nkeys: int
    nwkey: int
    subdirs: dict[str, int]
    keys: list[tuple[int, tuple[int, ...]]]
    words: tuple[int, ...]
    le: int
    lr: int


@dataclass
class RZBank:
    """Decoded ZEBRA bank retrieved from an RZ directory key/cycle."""

    bank_id: str | None
    nd: int
    nwords: int
    irec: int
    ip1: int
    icyc: int
    kvals: tuple[int, ...]
    raw_words: tuple[int, ...]
    data_words: tuple[int, ...]

    def as_floats(self) -> list[float]:
        """Unpack data words as big-endian IEEE-754 32-bit floats."""
        if not self.data_words:
            return []
        buf = struct.pack(f">{len(self.data_words)}I", *self.data_words)
        return list(struct.unpack(f">{len(self.data_words)}f", buf))

    def as_ints(self) -> list[int]:
        """Unpack data words as big-endian signed 32-bit integers."""
        if not self.data_words:
            return []
        buf = struct.pack(f">{len(self.data_words)}I", *self.data_words)
        return list(struct.unpack(f">{len(self.data_words)}i", buf))


def _parse_zebra_bank_payload(raw: tuple[int, ...]) -> tuple[str | None, int, tuple[int, ...]]:
    """Locate the ZEBRA bank header [IDH, NL, NS, ND, ...] inside an RZ object payload."""
    limit = min(24, max(0, len(raw) - 4))
    for idx in range(limit):
        b = struct.pack(">I", raw[idx])
        if all(32 <= ch <= 126 for ch in b):
            s = b.decode("ascii")
            if not any(ch.isalpha() for ch in s):
                continue
            cand_nl = raw[idx + 1]
            cand_ns = raw[idx + 2]
            cand_nd = raw[idx + 3]
            if cand_nl < 500 and cand_ns <= cand_nl and 0 < cand_nd <= len(raw) - idx:
                data_start = idx + 5  # [IDH, NL, NS, ND, status_word, data...]
                if data_start + cand_nd <= len(raw):
                    return s.strip(), cand_nd, raw[data_start : data_start + cand_nd]
                return s.strip(), len(raw) - data_start, raw[data_start:]
    return None, len(raw), raw


class RZFile:
    """Read-only CERNLIB ZEBRA RZ Exchange-mode file reader."""

    def __init__(self, path: str | Path, lrec: int | None = None) -> None:
        self.path = Path(path)
        self._fp = self.path.open("rb")
        self.lrec = lrec if lrec is not None else self._detect_lrec()

    def _detect_lrec(self) -> int:
        for cand in (1024, 512, 2048, 256, 4096):
            self._fp.seek(cand * 4)
            chunk = self._fp.read(32 * 4)
            if len(chunk) < 32 * 4:
                continue
            r2 = struct.unpack(">32I", chunk)
            ld, lf, ls, lk, lc, le, lr = r2[23:30]
            if 20 <= ld <= 200 and ld <= lf <= ls <= lk <= lc <= le <= lr and lr > 0 and lr % cand == 0:
                return cand
        return 1024

    def close(self) -> None:
        self._fp.close()

    def __enter__(self) -> "RZFile":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def read_record(self, recno: int) -> tuple[int, ...]:
        if recno < 1:
            raise ValueError(f"Invalid RZ record number: {recno}")
        self._fp.seek((recno - 1) * self.lrec * 4)
        data = self._fp.read(self.lrec * 4)
        n = len(data) // 4
        if n == 0:
            raise EOFError(f"Record {recno} beyond EOF in {self.path}")
        return struct.unpack(f">{n}I", data[: n * 4])

    def read_dir(self, recno: int = 2) -> RZDirectory:
        r0 = self.read_record(recno)
        name = decode_rz_name(r0[0:4])
        nsd = r0[22]
        ld, _lf, ls, lk, _lc, le, lr = r0[23:30]
        nkeys = r0[30]
        nwkey = r0[31]
        nrec_dir = r0[ld - 1]
        dir_recs = r0[ld : ld + nrec_dir]
        words_list: list[int] = []
        for rn in dir_recs:
            words_list.extend(self.read_record(rn))
        words = tuple(words_list)

        subdirs: dict[str, int] = {}
        for i in range(nsd):
            off = (ls - 1) + i * 7
            if off + 7 <= len(words):
                sname = decode_rz_name(words[off : off + 4])
                srec = words[off + 5] & 0x3FFFF
                if sname and srec > 0:
                    subdirs[sname] = srec

        keys: list[tuple[int, tuple[int, ...]]] = []
        stride = nwkey + 1
        for k in range(nkeys):
            off = (lk - 1) + k * stride
            if off + stride <= len(words):
                cyc_ptr = words[off]
                kvals = words[off + 1 : off + stride]
                keys.append((cyc_ptr, kvals))

        return RZDirectory(
            name=name,
            recno=recno,
            nsd=nsd,
            nkeys=nkeys,
            nwkey=nwkey,
            subdirs=subdirs,
            keys=keys,
            words=words,
            le=le,
            lr=lr,
        )

    def cd(self, path: str) -> RZDirectory:
        parts = [p for p in path.strip("/").split("/") if p]
        cur = self.read_dir(2)
        if parts and parts[0].upper() == cur.name.upper():
            parts = parts[1:]
        for part in parts:
            target = part.upper()
            if target in cur.subdirs:
                cur = self.read_dir(cur.subdirs[target])
            else:
                # Match ignoring minor special-char normalization (e.g. '_' vs '?')
                matched = None
                for k, rec in cur.subdirs.items():
                    if k.upper() == target:
                        matched = rec
                        break
                if matched is None:
                    raise KeyError(f"Subdirectory {part!r} not found in {cur.name!r} (available: {sorted(cur.subdirs)})")
                cur = self.read_dir(matched)
        return cur

    def walk(self, recno: int = 2, prefix: str = "", _visited: set[int] | None = None) -> list[tuple[str, RZDirectory]]:
        if _visited is None:
            _visited = set()
        if recno in _visited or recno < 1:
            return []
        _visited.add(recno)
        d = self.read_dir(recno)
        path = f"{prefix}/{d.name}"
        out: list[tuple[str, RZDirectory]] = [(path, d)]
        for _sname, srec in d.subdirs.items():
            out.extend(self.walk(srec, path, _visited))
        return out

    def read_bank(self, directory: RZDirectory, key_index: int = 0) -> RZBank:
        """Read and decode the ZEBRA bank referenced by ``directory.keys[key_index]``."""
        if not directory.keys:
            raise KeyError(f"Directory {directory.name!r} contains no keys")
        cyc_ptr, kvals = directory.keys[key_index]
        w = directory.words
        if cyc_ptr < 1 or cyc_ptr + 3 > len(w):
            raise ValueError(f"Invalid cycle pointer {cyc_ptr} in directory {directory.name!r}")
        c0, _c1, c2, c3 = w[cyc_ptr - 1 : cyc_ptr + 3]
        irec2 = (c0 >> 16) & 0xFFFF
        irec = (c2 >> 16) & 0xFFFF
        ip1 = c2 & 0xFFFF
        icyc = (c3 >> 20) & 0xFFF
        nwords = c3 & 0xFFFFF

        raw_list: list[int] = []
        rw = self.read_record(irec)
        pos = max(0, ip1 - 1)
        take = min(nwords, len(rw) - pos)
        raw_list.extend(rw[pos : pos + take])
        rem = nwords - take
        next_rec = irec2 if irec2 > 0 else irec + 1
        while rem > 0:
            rw = self.read_record(next_rec)
            take = min(rem, len(rw))
            raw_list.extend(rw[:take])
            rem -= take
            next_rec += 1

        raw = tuple(raw_list)
        bank_id, nd, data_words = _parse_zebra_bank_payload(raw)
        return RZBank(
            bank_id=bank_id,
            nd=nd,
            nwords=nwords,
            irec=irec,
            ip1=ip1,
            icyc=icyc,
            kvals=kvals,
            raw_words=raw,
            data_words=data_words,
        )


# ---------------------------------------------------------------------------
# L3 As-Built Geometry Parameter Container (DBL3 live or curated nominal)
# ---------------------------------------------------------------------------


@dataclass
class L3DBL3Params:
    """As-built L3 geometry & optical survey parameters extracted from DBL3/RZ.

    Defaults hold the verified 1999 CERN EOS ``db/99`` extracted values so
    ``--mode parametric`` offline/CI builds match the as-built L3 geometry.
    """

    source_mode: str = "parametric"  # "dbl3_eos" | "parametric"
    dbl3_dir: str | None = None
    dbl3_year: str | None = None
    banks_loaded: list[str] = field(default_factory=list)

    # BGO Barrel (24 half-rings on -z and +z from /DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA,PHI})
    bgo_barrel_r_front_neg: list[float] = field(default_factory=lambda: [
        522.3127, 523.5627, 525.6428, 528.5522, 532.2917, 536.8638,
        542.2722, 548.5220, 555.6201, 563.5740, 572.3936, 582.0896,
        592.6748, 604.1628, 616.5693, 629.9104, 644.2058, 659.4741,
        675.7383, 693.0200, 711.3447, 730.7390, 751.2302, 772.8491,
    ])
    bgo_barrel_r_back_neg: list[float] = field(default_factory=lambda: [
        762.3037, 763.5540, 765.6340, 768.5435, 772.2830, 776.8552,
        782.2637, 788.5134, 795.6118, 803.5659, 812.3857, 822.0820,
        832.6672, 844.1558, 856.5623, 869.9036, 884.1992, 899.4680,
        915.7322, 933.0142, 951.3391, 970.7336, 991.2249, 1012.8440,
    ])
    bgo_barrel_theta_neg: list[float] = field(default_factory=lambda: [
        1.5907, 1.6306, 1.6704, 1.7099, 1.7491, 1.7880,
        1.8265, 1.8646, 1.9022, 1.9393, 1.9758, 2.0117,
        2.0469, 2.0815, 2.1154, 2.1486, 2.1811, 2.2127,
        2.2437, 2.2739, 2.3033, 2.3319, 2.3597, 2.3868,
    ])
    bgo_barrel_r_front_pos: list[float] = field(default_factory=lambda: [
        523.9250, 524.8501, 527.3674, 530.1333, 533.8914, 538.1323,
        543.4094, 549.7341, 556.7822, 565.1174, 574.0183, 583.7769,
        594.6245, 605.9500, 618.5317, 631.8164, 646.0742, 661.4863,
        677.5317, 694.9573, 713.0195, 732.7202, 753.1921, 774.9924,
    ])
    bgo_barrel_r_back_pos: list[float] = field(default_factory=lambda: [
        763.9163, 764.8413, 767.3589, 770.1248, 773.8828, 778.1238,
        783.4011, 789.7261, 796.7742, 805.1096, 814.0107, 823.7693,
        834.6172, 845.9431, 858.5249, 871.8098, 886.0679, 901.4802,
        917.5259, 934.9514, 953.0142, 972.7148, 993.1873, 1014.9878,
    ])
    bgo_barrel_theta_pos: list[float] = field(default_factory=lambda: [
        1.5509, 1.5109, 1.4712, 1.4317, 1.3925, 1.3536,
        1.3151, 1.2770, 1.2394, 1.2023, 1.1658, 1.1299,
        1.0947, 1.0601, 1.0262, 0.9930, 0.9605, 0.9288,
        0.8979, 0.8677, 0.8383, 0.8097, 0.7819, 0.7548,
    ])
    bgo_barrel_nphi: int = 160

    # BGO Endcap 17-ring polar angles from /DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA} (keys 4,5)
    bgo_endcap_r_front: list[float] = field(default_factory=lambda: [
        791.8301, 792.2500, 793.4500, 775.1001, 756.7100, 740.6899,
        726.5701, 712.3999, 700.2200, 689.6101, 678.7900, 670.0300,
        662.0400, 654.8601, 648.3799, 642.4700, 637.3201,
    ])
    bgo_endcap_theta: list[float] = field(default_factory=lambda: [
        0.7233, 0.6914, 0.6607, 0.6290, 0.5967, 0.5659,
        0.5341, 0.5017, 0.4711, 0.4393, 0.4072, 0.3773,
        0.3468, 0.3166, 0.2861, 0.2548, 0.2239,
    ])

    # EGAP mean (R_mm, theta_rad) from /DBEC/EGAP/GEOM
    egap_r_mm: float = 937.0
    egap_theta_rad: float = 0.694

    # HCAL Barrel 9 ring z-centers (mm) & global shift from /DBHC/HCBAR/HCBGEOM/{RINGGEOM,BARPOS}
    hcal_ring_z_mm: list[float] = field(default_factory=lambda: [
        -2103.8, -1576.8, -1049.4, -524.6, 2.0, 528.7, 1055.2, 1581.6, 2108.8,
    ])
    hcal_barpos_shift_mm: tuple[float, float, float] = (-1.1, -0.8, 2.2)

    # Barrel Muon Spectrometer MI/MM/MO optical survey radii & half-widths from /DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER
    mub_r_mi_mm: float = 2729.9
    mub_r_mm_mm: float = 3756.0
    mub_r_mo_mm: float = 5225.0
    mub_mi_half_w_mm: float = 812.0
    mub_mm_inner_x_mm: float = 101.5
    mub_mm_outer_x_mm: float = 1319.5
    mub_mo_inner_x_mm: float = 101.5
    mub_mo_outer_x_mm: float = 1928.5

    # Forward-Backward Muon Spectrometer inner radius & length from /DBMU/CONSTANT/FB/GEOCHAM/1
    muf_r_in_mm: float = 1380.0
    muf_chamber_len_mm: float = 2988.8

    # SMD 6-DOF alignment (dx, dy, dz [mm], rx, ry, rz [rad]) from /DBVS/ALIGNMENT/ALPAR/1
    smd_alignment_6dof: tuple[float, float, float, float, float, float] = (
        0.2119, -0.5490, -1.3026, -0.0009, -0.0005, 0.0029
    )

    # Luminosity Monitor (SLUM & LUMI BGO) from /DBFL/SILICON/GEOMETRY/1 & /DBFL/BGO/SURVEY/1
    slum_z_mm: float = 2700.0
    slum_sector_deg: float = 11.25
    lumi_r_in_mm: float = 68.0
    lumi_z_center_mm: float = 2868.38

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "source_mode": self.source_mode,
            "dbl3_dir": self.dbl3_dir,
            "dbl3_year": self.dbl3_year,
            "banks_loaded": list(self.banks_loaded),
            "bgo_barrel_rings_per_side": len(self.bgo_barrel_r_front_neg),
            "bgo_barrel_r_front_min_mm": round(min(self.bgo_barrel_r_front_neg), 3),
            "hcal_ring_z_mm": [round(z, 2) for z in self.hcal_ring_z_mm],
            "mub_survey_radii_mm": [
                round(self.mub_r_mi_mm, 2),
                round(self.mub_r_mm_mm, 2),
                round(self.mub_r_mo_mm, 2),
            ],
            "muf_r_in_mm": round(self.muf_r_in_mm, 2),
            "slum_z_mm": round(self.slum_z_mm, 2),
            "lumi_z_center_mm": round(self.lumi_z_center_mm, 2),
        }


def _finite_in_range(vals: list[float], lo: float, hi: float) -> bool:
    return bool(vals) and all(math.isfinite(v) and lo <= v <= hi for v in vals)


def extract_l3_dbl3(dbl3_dir: str | Path) -> L3DBL3Params:
    """Read real CERN L3 DBL3/RZ files from ``dbl3_dir`` (e.g. ``.../db/99``) into ``L3DBL3Params``."""
    base = Path(dbl3_dir)
    if not base.is_dir():
        raise FileNotFoundError(f"L3 DBL3 directory not found: {base}")

    params = L3DBL3Params(
        source_mode="dbl3_eos",
        dbl3_dir=str(base),
        dbl3_year=base.name,
        banks_loaded=[],
    )

    # 1. ECAL (BGO barrel/endcap coordinates + EGAP geometry)
    ecal_path = base / "ecal"
    if ecal_path.is_file():
        with RZFile(ecal_path) as rz:
            try:
                d_rad = rz.cd("/DBEC/PHYSICAL_CONS/POSITION/RADIUS")
                d_th = rz.cd("/DBEC/PHYSICAL_CONS/POSITION/THETA")
                if d_rad.nkeys >= 4 and d_th.nkeys >= 4:
                    r_fn = rz.read_bank(d_rad, 0).as_floats()[2:26]
                    r_bn = rz.read_bank(d_rad, 1).as_floats()[2:26]
                    r_fp = rz.read_bank(d_rad, 2).as_floats()[2:26]
                    r_bp = rz.read_bank(d_rad, 3).as_floats()[2:26]
                    th_n = rz.read_bank(d_th, 0).as_floats()[2:26]
                    th_p = rz.read_bank(d_th, 2).as_floats()[2:26]
                    if (
                        len(r_fn) == 24
                        and _finite_in_range(r_fn, 450.0, 900.0)
                        and _finite_in_range(r_bn, 650.0, 1200.0)
                        and _finite_in_range(th_n, 1.5, 2.6)
                        and _finite_in_range(th_p, 0.5, 1.65)
                    ):
                        params.bgo_barrel_r_front_neg = r_fn
                        params.bgo_barrel_r_back_neg = r_bn
                        params.bgo_barrel_r_front_pos = r_fp
                        params.bgo_barrel_r_back_pos = r_bp
                        params.bgo_barrel_theta_neg = th_n
                        params.bgo_barrel_theta_pos = th_p
                        params.banks_loaded.append("ecal:/DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA}")
                if d_rad.nkeys >= 6 and d_th.nkeys >= 6:
                    r_ec = rz.read_bank(d_rad, 4).as_floats()[2:19]
                    th_ec = rz.read_bank(d_th, 4).as_floats()[2:19]
                    if len(r_ec) == 17 and _finite_in_range(r_ec, 500.0, 1000.0) and _finite_in_range(th_ec, 0.15, 0.9):
                        params.bgo_endcap_r_front = r_ec
                        params.bgo_endcap_theta = th_ec
                        params.banks_loaded.append("ecal:/DBEC/PHYSICAL_CONS/POSITION/ENDCAP")
            except (KeyError, ValueError, EOFError):
                pass

            try:
                d_egap = rz.cd("/DBEC/EGAP/GEOM")
                if d_egap.nkeys >= 1:
                    vals = rz.read_bank(d_egap, 0).as_floats()
                    rs = [vals[i] for i in range(0, min(len(vals), 288), 3) if 800.0 < vals[i] < 1100.0]
                    ths = [vals[i + 1] for i in range(0, min(len(vals), 288), 3) if 0.55 < vals[i + 1] < 0.85]
                    if rs and ths:
                        params.egap_r_mm = float(statistics.mean(rs))
                        params.egap_theta_rad = float(statistics.mean(ths))
                        params.banks_loaded.append("ecal:/DBEC/EGAP/GEOM")
            except (KeyError, ValueError, EOFError):
                pass

    # 2. HCAL (9 barrel ring z-positions & global shift)
    hcal_path = base / "hcal"
    if hcal_path.is_file():
        with RZFile(hcal_path) as rz:
            try:
                d_ring = rz.cd("/DBHC/HCBAR/HCBGEOM/RINGGEOM")
                vals = rz.read_bank(d_ring, 0).as_floats()
                # Layout: [0, 0] + 9 rings * 6 floats (dx, dy, z, rx, ry, rz)
                if len(vals) >= 56:
                    zs = [vals[2 + 6 * r + 2] for r in range(9)]
                    if _finite_in_range(zs, -2400.0, 2400.0) and zs[0] < zs[-1]:
                        params.hcal_ring_z_mm = zs
                        params.banks_loaded.append("hcal:/DBHC/HCBAR/HCBGEOM/RINGGEOM")
            except (KeyError, ValueError, EOFError):
                pass
            try:
                d_bar = rz.cd("/DBHC/HCBAR/HCBGEOM/BARPOS")
                vals = rz.read_bank(d_bar, 0).as_floats()
                if len(vals) >= 5 and _finite_in_range(vals[2:5], -50.0, 50.0):
                    params.hcal_barpos_shift_mm = (vals[2], vals[3], vals[4])
                    params.banks_loaded.append("hcal:/DBHC/HCBAR/HCBGEOM/BARPOS")
            except (KeyError, ValueError, EOFError):
                pass

    # 3. MUCH (Barrel MI/MM/MO optical survey radii + FB muon chamber geometry)
    much_path = base / "much"
    if much_path.is_file():
        with RZFile(much_path) as rz:
            try:
                d_yc = rz.cd("/DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER")
                mi_vals: list[float] = []
                mm_vals: list[float] = []
                mo_vals: list[float] = []
                for ki in range(min(d_yc.nkeys, 16)):
                    f = rz.read_bank(d_yc, ki).as_floats()
                    if len(f) >= 40:
                        # 0..1, 10..11 = MI; 2..5, 12..15 = MM; 6..9, 16..19 = MO
                        mi_c = [f[i] for i in (0, 1, 10, 11) if 2400.0 < f[i] < 3000.0]
                        mm_c = [f[i] for i in (2, 3, 4, 5, 12, 13, 14, 15) if 3400.0 < f[i] < 4100.0]
                        mo_c = [f[i] for i in (6, 7, 8, 9, 16, 17, 18, 19) if 4900.0 < f[i] < 5500.0]
                        mi_vals.extend(mi_c)
                        mm_vals.extend(mm_c)
                        mo_vals.extend(mo_c)
                        if ki == 0 and f[21] > 500.0 and f[25] > 1000.0 and f[29] > 1500.0:
                            params.mub_mi_half_w_mm = float(f[21])
                            params.mub_mm_inner_x_mm = float(f[24])
                            params.mub_mm_outer_x_mm = float(f[25])
                            params.mub_mo_inner_x_mm = float(f[28])
                            params.mub_mo_outer_x_mm = float(f[29])
                if mi_vals and mm_vals and mo_vals:
                    params.mub_r_mi_mm = float(statistics.mean(mi_vals))
                    params.mub_r_mm_mm = float(statistics.mean(mm_vals))
                    params.mub_r_mo_mm = float(statistics.mean(mo_vals))
                    params.banks_loaded.append("much:/DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER")
            except (KeyError, ValueError, EOFError):
                pass
            try:
                d_fb = rz.cd("/DBMU/CONSTANT/FB/GEOCHAM/1")
                for ki in range(d_fb.nkeys):
                    f = rz.read_bank(d_fb, ki).as_floats()
                    if len(f) >= 20 and 1200.0 < f[16] < 1600.0 and 2500.0 < f[19] < 3500.0:
                        params.muf_r_in_mm = float(f[16])
                        params.muf_chamber_len_mm = float(f[19])
                        params.banks_loaded.append("much:/DBMU/CONSTANT/FB/GEOCHAM/1")
                        break
            except (KeyError, ValueError, EOFError):
                pass

    # 4. VSMD (SMD 6-DOF alignment)
    vsmd_path = base / "vsmd"
    if vsmd_path.is_file():
        with RZFile(vsmd_path) as rz:
            try:
                d_al = rz.cd("/DBVS/ALIGNMENT/ALPAR/1")
                if d_al.nkeys >= 1:
                    f = rz.read_bank(d_al, -1).as_floats()
                    if len(f) >= 6 and _finite_in_range(f[:3], -20.0, 20.0) and _finite_in_range(f[3:6], -0.2, 0.2):
                        params.smd_alignment_6dof = (f[0], f[1], f[2], f[3], f[4], f[5])
                        params.banks_loaded.append("vsmd:/DBVS/ALIGNMENT/ALPAR/1")
            except (KeyError, ValueError, EOFError):
                pass

    # 5. FLUM (SLUM geometry + LUMI BGO survey)
    flum_path = base / "flum"
    if flum_path.is_file():
        with RZFile(flum_path) as rz:
            try:
                d_sil = rz.cd("/DBFL/SILICON/GEOMETRY/1")
                if d_sil.nkeys >= 1:
                    f = rz.read_bank(d_sil, -1).as_floats()
                    if len(f) >= 4 and 2500.0 <= f[0] <= 2800.0 and 5.0 <= f[3] <= 30.0:
                        params.slum_z_mm = float(f[0])
                        params.slum_sector_deg = float(f[3])
                        params.banks_loaded.append("flum:/DBFL/SILICON/GEOMETRY/1")
            except (KeyError, ValueError, EOFError):
                pass
            try:
                d_bgo = rz.cd("/DBFL/BGO/SURVEY/1")
                if d_bgo.nkeys >= 1:
                    f = rz.read_bank(d_bgo, -1).as_floats()
                    if len(f) >= 13 and 50.0 <= f[0] <= 100.0 and 2700.0 <= abs(f[12]) <= 3100.0:
                        params.lumi_r_in_mm = float(f[0])
                        params.lumi_z_center_mm = abs(float(f[12]))
                        params.banks_loaded.append("flum:/DBFL/BGO/SURVEY/1")
            except (KeyError, ValueError, EOFError):
                pass

    return params
