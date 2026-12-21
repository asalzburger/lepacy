"""Pure-Python CERNLIB ZEBRA FZ reader (Exchange `.fxinit` and Native `.fzinit` modes).

Decodes GEANT3 ``GSAVE('INIT')`` / ``GFOUT`` ZEBRA FZ files into exact
relocation-indexed ``ZebraStore`` objects keyed by the GEANT3 structure ID
(``1=PART``, ``2=MATE``, ``3=TMED``, ``4=VOLU``, ``5=ROTM``, ``6=SETS``).

Supports both:
- **Exchange mode (`.fxinit`)**: fixed-length physical blocks (typically
  ``LREC = 8100`` 32-bit big-endian words) with 8-word steering headers
  starting with magic ``0x0123CDEF 0x80708070 0x4321ABCD 0x80618061`` and
  fast continuation blocks.
- **Native mode (`.fzinit`)**: big-endian Fortran unformatted sequential
  records carrying a pilot header record (``type in (2, 3)``) followed by
  continuation records (``type == 7``) holding the exact same ZEBRA bank
  payload and relocation table.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

ZEBRA_EXCHANGE_MAGIC_0 = 0x0123CDEF
ZEBRA_EXCHANGE_MAGIC_1 = 0x80708070
ZEBRA_EXCHANGE_MAGIC_2 = 0x4321ABCD
ZEBRA_EXCHANGE_MAGIC_3 = 0x80618061
ZEBRA_PILOT_CHECK_FLOAT = 0x4640E400  # IEEE 754 big-endian float 12345.0

GEANT3_KEY_NAMES: dict[int, str] = {
    0: "RUNG",
    1: "PART",
    2: "MATE",
    3: "TMED",
    4: "VOLU",
    5: "ROTM",
    6: "SETS",
}


def word_to_str(w: int) -> str:
    """Decode one big-endian 32-bit Hollerith word to a 4-char ASCII string."""
    return struct.pack(">I", w & 0xFFFFFFFF).decode("latin1")


def word_to_float(w: int) -> float:
    """Decode one big-endian 32-bit IEEE 754 float word."""
    return struct.unpack(">f", struct.pack(">I", w & 0xFFFFFFFF))[0]


def words_to_str(words: list[int] | tuple[int, ...]) -> str:
    """Decode a sequence of Hollerith words to a stripped ASCII string."""
    return "".join(word_to_str(w) for w in words).rstrip("\x00 ").strip()


def str_to_word(text: str) -> int:
    """Encode a 4-char ASCII string into a big-endian 32-bit Hollerith word."""
    padded = text.encode("latin1")[:4].ljust(4, b" ")
    return struct.unpack(">I", padded)[0]


def float_to_word(val: float) -> int:
    """Encode a Python float into a big-endian 32-bit IEEE 754 word."""
    return struct.unpack(">I", struct.pack(">f", float(val)))[0]


@dataclass(frozen=True)
class ZebraBank:
    """One decoded CERNLIB ZEBRA bank."""

    addr: int
    idh: str
    idn: int
    nl: int
    ns: int
    nd: int
    status: int
    l_next: int
    l_up: int
    l_orig: int
    links: tuple[int, ...]
    data: tuple[int, ...]

    def data_float(self, index: int) -> float:
        return word_to_float(self.data[index])

    def data_int(self, index: int) -> int:
        w = self.data[index]
        return w - 0x100000000 if w >= 0x80000000 else w

    def data_fint(self, index: int) -> int:
        """GEANT3 frequently stores integer counts/IDs as single-precision floats."""
        return int(round(self.data_float(index)))

    def data_str(self, start: int, count: int) -> str:
        return words_to_str(self.data[start : start + count])


class ZebraStore:
    """Relocation-table-indexed view over one ZEBRA FZ data structure."""

    def __init__(
        self,
        bank_words: list[int] | tuple[int, ...],
        segments: list[tuple[int, int, int]],
        lentry: int,
        user_header: tuple[int, ...] = (),
    ) -> None:
        self.bank_words = tuple(bank_words)
        self.segments = list(segments)
        self.lentry = lentry
        self.user_header = user_header
        self._cache: dict[int, ZebraBank] = {}

    def resolve_index(self, addr: int) -> int | None:
        """Map an original ZEBRA store pointer to its 0-based index in ``bank_words``."""
        if addr <= 0:
            return None
        for start, end, offset in self.segments:
            if start <= addr < end:
                return offset + (addr - start)
        return None

    def bank(self, addr: int) -> ZebraBank | None:
        """Decode the ZEBRA bank at original store address ``addr``."""
        if addr <= 0:
            return None
        cached = self._cache.get(addr)
        if cached is not None:
            return cached
        idx = self.resolve_index(addr)
        if idx is None:
            return None
        bw = self.bank_words
        if idx + 9 > len(bw):
            return None
        l_next = bw[idx]
        l_up = bw[idx + 1]
        l_orig = bw[idx + 2]
        idn = bw[idx + 3]
        idh = word_to_str(bw[idx + 4])
        nl = bw[idx + 5]
        ns = bw[idx + 6]
        nd = bw[idx + 7]
        status = bw[idx + 8]
        if idx - nl < 0 or idx + 9 + nd > len(bw):
            return None
        links = tuple(bw[idx - j] for j in range(1, nl + 1))
        data = bw[idx + 9 : idx + 9 + nd]
        zb = ZebraBank(
            addr=addr,
            idh=idh,
            idn=idn,
            nl=nl,
            ns=ns,
            nd=nd,
            status=status,
            l_next=l_next,
            l_up=l_up,
            l_orig=l_orig,
            links=links,
            data=data,
        )
        self._cache[addr] = zb
        return zb

    def entry_bank(self) -> ZebraBank:
        b = self.bank(self.lentry)
        if b is None:
            raise ValueError(f"Unable to resolve ZEBRA entry bank at 0x{self.lentry:x}")
        return b


def _build_segments(reloc_table: list[int] | tuple[int, ...]) -> list[tuple[int, int, int]]:
    segs: list[tuple[int, int, int]] = []
    cur = 0
    for i in range(0, len(reloc_table) - 1, 2):
        start, end = reloc_table[i], reloc_table[i + 1]
        if end < start:
            continue
        segs.append((start, end, cur))
        cur += end - start
    return segs


def _load_exchange_fz(raw: bytes) -> dict[int, ZebraStore]:
    if len(raw) < 32 or len(raw) % 4 != 0:
        raise ValueError(f"Invalid ZEBRA FZ exchange file size: {len(raw)} bytes")
    words = struct.unpack(f">{len(raw) // 4}I", raw)
    lrec = words[4] & 0x00FFFFFF
    if lrec < 16 or len(words) < lrec:
        raise ValueError(f"Invalid ZEBRA FZ exchange LREC: {lrec}")

    n_phys = len(words) // lrec
    stream: list[int] = []
    for r in range(n_phys):
        off = r * lrec
        if (
            words[off] == ZEBRA_EXCHANGE_MAGIC_0
            and words[off + 1] == ZEBRA_EXCHANGE_MAGIC_1
            and words[off + 2] == ZEBRA_EXCHANGE_MAGIC_2
            and words[off + 3] == ZEBRA_EXCHANGE_MAGIC_3
        ):
            stream.extend(words[off + 8 : off + lrec])
        else:
            stream.extend(words[off : off + lrec])

    pos = 0
    stores: dict[int, ZebraStore] = {}
    while pos + 2 <= len(stream):
        lr_len = stream[pos]
        lr_type = stream[pos + 1]
        if lr_type == 1:
            # End-of-run or end-of-file marker
            if lr_len == 4 and pos + 2 < len(stream) and stream[pos + 2] == 0xFFFFFFFF:
                break
            pos += 2 + lr_len
            continue
        if lr_type == 5:
            # Padding record to physical block boundary
            pos += 2 + lr_len
            continue
        if lr_type in (2, 3) and lr_len >= 12:
            data = stream[pos + 2 : pos + 2 + lr_len]
            if data[0] == ZEBRA_PILOT_CHECK_FLOAT:
                nw_tab = data[6]
                nw_bk = data[7]
                lentry = data[8]
                nw_uh = data[9]
                uh = tuple(data[10 : 10 + nw_uh])
                bk_start = len(data) - nw_bk
                tab = data[10 + nw_uh : bk_start]
                bk = data[bk_start:]
                if nw_tab != len(tab):
                    tab = data[10 + nw_uh : 10 + nw_uh + nw_tab]
                key = uh[1] if len(uh) > 1 else -1
                stores[key] = ZebraStore(bk, _build_segments(tab), lentry, uh)
        pos += 2 + lr_len
    return stores


def _load_native_fz(raw: bytes) -> dict[int, ZebraStore]:
    recs: list[tuple[int, ...]] = []
    pos = 0
    n = len(raw)
    while pos + 8 <= n:
        recl = struct.unpack(">I", raw[pos : pos + 4])[0]
        if recl == 0 or recl % 4 != 0 or pos + 8 + recl > n:
            break
        end_recl = struct.unpack(">I", raw[pos + 4 + recl : pos + 8 + recl])[0]
        if end_recl != recl:
            raise ValueError(
                f"Fortran record length mismatch at byte {pos}: head={recl}, tail={end_recl}"
            )
        recs.append(struct.unpack(f">{recl // 4}I", raw[pos + 4 : pos + 4 + recl]))
        pos += 8 + recl

    stores: dict[int, ZebraStore] = {}
    i = 0
    while i < len(recs):
        w = recs[i]
        if len(w) >= 12 and w[1] in (2, 3) and w[2] == ZEBRA_PILOT_CHECK_FLOAT:
            nw_tab = w[8]
            nw_bk = w[9]
            lentry = w[10]
            nw_uh = w[11]
            uh = tuple(w[12 : 12 + nw_uh])
            tab = list(w[12 + nw_uh : 12 + nw_uh + nw_tab])
            j = i + 1
            # In ZEBRA FZ Native mode:
            # - type 4 carries overflow / separate relocation table
            # - type 7 carries intermediate bank material chunks
            # - type 8 carries the final bank material chunk
            while len(tab) < nw_tab and j < len(recs) and len(recs[j]) >= 2 and recs[j][1] == 4:
                tab.extend(recs[j][2:])
                j += 1
            bk: list[int] = []
            while len(bk) < nw_bk and j < len(recs):
                rw = recs[j]
                if len(rw) >= 2 and rw[1] in (7, 8):
                    bk.extend(rw[2:])
                    j += 1
                    if rw[1] == 8:
                        break
                else:
                    break
            key = uh[1] if len(uh) > 1 else -1
            stores[key] = ZebraStore(bk[:nw_bk], _build_segments(tab[:nw_tab]), lentry, uh)
            i = j
        else:
            i += 1
    return stores


def load_zebra_fz(path: str | Path) -> dict[int, ZebraStore]:
    """Auto-detect and load a ZEBRA FZ Exchange (`.fxinit`) or Native (`.fzinit`) file."""
    raw = Path(path).read_bytes()
    if len(raw) < 16:
        raise ValueError(f"File too small to be a ZEBRA FZ archive: {path}")
    w0, w1, w2, w3 = struct.unpack(">4I", raw[:16])
    if (
        w0 == ZEBRA_EXCHANGE_MAGIC_0
        and w1 == ZEBRA_EXCHANGE_MAGIC_1
        and w2 == ZEBRA_EXCHANGE_MAGIC_2
        and w3 == ZEBRA_EXCHANGE_MAGIC_3
    ):
        return _load_exchange_fz(raw)
    return _load_native_fz(raw)
