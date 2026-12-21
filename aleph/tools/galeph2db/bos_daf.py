"""Pure-Python reader for ALEPH BOS Direct-Access Files (e.g. ``adbs314.daf``).

Reads native little-endian IEEE 32-bit BOS DAF databases without requiring
CERNLIB or Fortran. Supports ``ADBR`` epoch lookup and exact ``ALGTDB``
nearest-``<=`` bank resolution.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


BOS_DAF_MAGIC = 31217

# Column order in the ADBR (NR=0) epoch table (16 columns):
# Period, FirstRun, followed by 14 per-subdetector setup codes.
ADBR_SETUP_NAMES: tuple[str, ...] = (
    "BP",
    "VD",
    "IT",
    "TP",
    "EC",
    "LC",
    "SA",
    "HC",
    "MU",
    "TR",
    "GE",
    "DB",
    "SI",
    "BC",
)


def int_to_float(word: int) -> float:
    """Reinterpret a signed/unsigned 32-bit BOS integer word as IEEE float32."""
    return struct.unpack("<f", struct.pack("<i", word))[0]


def float_to_int(val: float) -> int:
    """Pack an IEEE float32 into a signed 32-bit BOS integer word."""
    return struct.unpack("<i", struct.pack("<f", float(val)))[0]


def int_to_ascii4(word: int) -> str:
    """Decode one 32-bit Hollerith word to a 4-character ASCII string."""
    return struct.pack("<i", word).decode("ascii", errors="replace")


def ascii_to_ints(text: str, nwords: int) -> list[int]:
    """Encode an ASCII string padded with spaces into ``nwords`` 32-bit words."""
    raw = text.ljust(nwords * 4)[: nwords * 4].encode("ascii", errors="replace")
    return list(struct.unpack(f"<{nwords}i", raw))


def words_to_str(words: Iterable[int]) -> str:
    """Decode a sequence of 32-bit Hollerith words into a stripped string."""
    return "".join(int_to_ascii4(w) for w in words).rstrip()


@dataclass(frozen=True)
class BosTable:
    """A tabular BOS bank (2-word mini-header ``[ncol, nrow]`` + row payload).

    Uses 1-based row and column indices on helper accessors to mirror
    ALEPH Fortran macros ``ITABL(ID, IROW, ICOL)`` and ``RTABL(ID, IROW, ICOL)``.
    """

    name: str
    nr: int
    ncol: int
    nrow: int
    words: tuple[int, ...]

    @classmethod
    def from_raw_words(cls, name: str, nr: int, raw: list[int] | tuple[int, ...]) -> "BosTable":
        if len(raw) < 2:
            raise ValueError(f"BOS bank {name}({nr}) too short ({len(raw)} words)")
        ncol = int(raw[0])
        nrow = int(raw[1])
        payload = tuple(raw[2 : 2 + ncol * nrow])
        return cls(name=name, nr=nr, ncol=ncol, nrow=nrow, words=payload)

    def _idx(self, row: int, col: int) -> int:
        if row < 1 or row > self.nrow:
            raise IndexError(f"{self.name}({self.nr}): row {row} out of range 1..{self.nrow}")
        if col < 1 or col > self.ncol:
            raise IndexError(f"{self.name}({self.nr}): col {col} out of range 1..{self.ncol}")
        return (row - 1) * self.ncol + (col - 1)

    def itabl(self, row: int, col: int) -> int:
        return self.words[self._idx(row, col)]

    def rtabl(self, row: int, col: int) -> float:
        return int_to_float(self.words[self._idx(row, col)])

    def chaint(self, row: int, col: int) -> str:
        return int_to_ascii4(self.words[self._idx(row, col)])

    def alstin(self, row: int, start_col: int, nwords: int = 4) -> str:
        base = self._idx(row, start_col)
        return words_to_str(self.words[base : base + nwords])


@dataclass(frozen=True)
class AdbrEpoch:
    """One row of the ALEPH ``ADBR`` epoch/setup-code table."""

    period: int
    first_run: int
    setup_codes: dict[str, int]

    def setup(self, det: str) -> int:
        return self.setup_codes.get(det.upper(), 0)


class BosBankStore:
    """In-memory BOS bank store supporting ``ALGTDB`` and ``ADBR`` lookup.

    Used directly by unit tests (synthetic banks) and subclassed by :class:`BosDafFile`.
    """

    def __init__(self) -> None:
        self._banks: dict[tuple[str, int], tuple[int, ...]] = {}
        self._nrs_by_name: dict[str, list[int]] = {}

    def add_raw_bank(self, name: str, nr: int, raw_words: Iterable[int]) -> None:
        key_name = name.ljust(4)[:4]
        self._banks[(key_name, int(nr))] = tuple(int(w) for w in raw_words)
        nrs = self._nrs_by_name.setdefault(key_name, [])
        if int(nr) not in nrs:
            nrs.append(int(nr))
            nrs.sort()

    def add_table(self, name: str, nr: int, ncol: int, rows: list[list[int]]) -> None:
        raw: list[int] = [ncol, len(rows)]
        for row in rows:
            if len(row) != ncol:
                raise ValueError(f"{name}({nr}): expected {ncol} words/row, got {len(row)}")
            raw.extend(row)
        self.add_raw_bank(name, nr, raw)

    def bank_nrs(self, name: str) -> list[int]:
        return list(self._nrs_by_name.get(name.ljust(4)[:4], ()))

    def has_bank(self, name: str, nr: int) -> bool:
        return (name.ljust(4)[:4], int(nr)) in self._banks

    def read_raw(self, name: str, nr: int) -> tuple[int, ...]:
        key = (name.ljust(4)[:4], int(nr))
        if key not in self._banks:
            raise KeyError(f"BOS bank {key[0]}({key[1]}) not found")
        return self._banks[key]

    def read_table(self, name: str, nr: int) -> BosTable:
        key_name = name.ljust(4)[:4]
        return BosTable.from_raw_words(key_name, nr, self.read_raw(key_name, nr))

    def algtdb(self, name: str, key: int) -> BosTable | None:
        """ALEPH ``ALGTDB`` lookup: return bank with largest ``NR <= key``."""
        nrs = self.bank_nrs(name)
        if not nrs:
            return None
        eligible = [nr for nr in nrs if nr <= key]
        if not eligible:
            return None
        return self.read_table(name, max(eligible))

    def get_adbr_epochs(self) -> list[AdbrEpoch]:
        tbl = self.read_table("ADBR", 0)
        epochs: list[AdbrEpoch] = []
        for r in range(1, tbl.nrow + 1):
            period = tbl.itabl(r, 1)
            first_run = tbl.itabl(r, 2)
            codes: dict[str, int] = {}
            for idx, det in enumerate(ADBR_SETUP_NAMES):
                col = 3 + idx
                if col <= tbl.ncol:
                    codes[det] = tbl.itabl(r, col)
            epochs.append(AdbrEpoch(period=period, first_run=first_run, setup_codes=codes))
        return epochs

    def resolve_epoch(self, *, period: int | None = None, run: int | None = None) -> AdbrEpoch:
        """Select an ``ADBR`` epoch by exact period (default: latest LEP2 ``200000``) or run number."""
        epochs = self.get_adbr_epochs()
        if not epochs:
            raise ValueError("ADBR(0) contains no epochs")
        if run is not None:
            eligible = [e for e in epochs if e.first_run <= run]
            if not eligible:
                return epochs[0]
            return eligible[-1]
        if period is not None:
            for e in epochs:
                if e.period == period:
                    return e
            raise ValueError(f"Period {period} not found in ADBR(0); available: {[e.period for e in epochs]}")
        return epochs[-1]


class BosDafFile(BosBankStore):
    """Direct reader for an ALEPH BOS DAF binary file (e.g. ``adbs314.daf``)."""

    def __init__(self, daf_path: str | Path) -> None:
        super().__init__()
        self.path = Path(daf_path)
        self._data = self.path.read_bytes()

        # BOS DAF master header resides in 1-based record 3 (offset 2 * 4096 = 8192 bytes)
        if len(self._data) < 3 * 4096:
            raise ValueError(f"{self.path} is too small to be a BOS DAF file ({len(self._data)} bytes)")

        hdr = struct.unpack_from("<8i", self._data, 2 * 4096)
        self.words_per_rec = hdr[0]
        self.n_records = hdr[1]
        self.next_free_rec = hdr[2]
        self.first_dir_rec = hdr[3]
        self.n_dir_recs = hdr[4]
        self.password = hdr[5]
        self.rec_bytes = self.words_per_rec * 4

        if self.words_per_rec <= 0 or self.rec_bytes != 4096:
            raise ValueError(f"Unsupported BOS DAF record size: {self.words_per_rec} words ({self.rec_bytes} bytes)")

        self._index: dict[tuple[str, int], tuple[int, int]] = {}  # (name, nr) -> (nd_words, start_rec_1based)
        self._load_directory()

    def _read_rec(self, rec_1based: int) -> tuple[int, ...]:
        off = (rec_1based - 1) * self.rec_bytes
        return struct.unpack_from(f"<{self.words_per_rec}i", self._data, off)

    def _load_directory(self) -> None:
        for r in range(self.first_dir_rec, self.first_dir_rec + self.n_dir_recs):
            w = self._read_rec(r)
            nwords = w[4]
            for i in range(5, 5 + nwords, 5):
                name = int_to_ascii4(w[i])
                nr = w[i + 1]
                nd = w[i + 3]
                start_rec = w[i + 4]
                self._index[(name, nr)] = (nd, start_rec)
                nrs = self._nrs_by_name.setdefault(name, [])
                if nr not in nrs:
                    nrs.append(nr)
        for nrs in self._nrs_by_name.values():
            nrs.sort()

    @property
    def total_banks(self) -> int:
        return len(self._index)

    @property
    def unique_bank_names(self) -> int:
        return len(self._nrs_by_name)

    def has_bank(self, name: str, nr: int) -> bool:
        return (name.ljust(4)[:4], int(nr)) in self._index or super().has_bank(name, nr)

    def read_raw(self, name: str, nr: int) -> tuple[int, ...]:
        key = (name.ljust(4)[:4], int(nr))
        if key in self._banks:
            return self._banks[key]
        if key not in self._index:
            raise KeyError(f"BOS bank {key[0]}({key[1]}) not found in {self.path.name}")

        nd, start_rec = self._index[key]
        name_i = struct.unpack("<i", key[0].encode("ascii"))[0]
        rw = self._read_rec(start_rec)

        header_pos: int | None = None
        for j in range(1, self.words_per_rec - 3):
            if rw[j] == name_i and rw[j + 1] == nr and rw[j + 2] == self.password:
                header_pos = j
                break
        if header_pos is None:
            raise RuntimeError(f"BOS bank header {key[0]}({nr}) not found in record {start_rec}")

        out: list[int] = []
        cur_rec = start_rec
        cur_p = header_pos
        while len(out) < nd:
            rw = self._read_rec(cur_rec)
            seg_nd = rw[cur_p + 3]
            if seg_nd <= 0:
                raise RuntimeError(f"Invalid segment length {seg_nd} while reading {key[0]}({nr}) rec {cur_rec}")
            out.extend(rw[cur_p + 4 : cur_p + 4 + seg_nd])
            cur_rec += 1
            cur_p = 1

        res = tuple(out[:nd])
        self._banks[key] = res
        return res
