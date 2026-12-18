"""Streaming parser for DELPHI CARGO ASCII files (.asc).

Supports:
- `*MATC` (material constants), `*GEOM` (DETG geometry & SDVG sensing devices),
  and clean skipping/counting of `*CALB` (calibration) records.
- Compact `*FIELD <nwords>,<v1>,<v2>,...` blocks with arbitrary multi-line
  continuations.
- Fortran formatted `*DBF <FIELD> (<format>)` blocks (text, A4 strings, and
  numeric arrays).
- DELPHI Y2K date normalization (`yymmdd` with `year = 1900 + yymmdd // 10000`,
  e.g. `880101` -> `1988-01-01`, `1000101` -> `2000-01-01`, `1010507` -> `2001-05-07`).
- Multi-file update merging for CARGO update flags (`.B`, `.C`, `.F`, `.W`, `.Z`)
  with optional Validity Point (`vp`) filtering (`YYYY-MM-DD`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

_HEADER_RE = re.compile(r"^\*(MATC|GEOM|CALB)\s+(\S+)")
_DBF_RE = re.compile(r"^\*DBF\s+([A-Z0-9]{1,8})\s*(.*)$")
_FIELD_RE = re.compile(r"^\*([A-Z0-9]{1,8})(?:\s+(.*))?$")
_UPDATE_FLAG_RE = re.compile(r"^(.*)\.([BCFWZ])$")

_TEXT_DBF_FIELDS = frozenset({"COMM", "DESC", "COMG"})
_STRING_DBF_FIELDS = frozenset({"MATS", "REPL", "REPS", "CONS", "SHAP"})


def normalize_delphi_date(date_raw: str, time_raw: str = "0") -> str | None:
    """Convert DELPHI `(yymmdd, hhmmss)` integers (with Y2K 100MMDD/101MMDD) to ISO-8601.

    Examples:
        ('880101', '0')       -> '1988-01-01T00:00:00'
        ('1000101', '0')      -> '2000-01-01T00:00:00'
        ('1010507', '143022') -> '2001-05-07T14:30:22'
    """
    d_s = date_raw.strip()
    if not d_s:
        return None
    try:
        d_int = int(d_s)
    except ValueError:
        return None
    if d_int <= 0:
        return None

    year = 1900 + (d_int // 10000)
    month = (d_int // 100) % 100
    day = d_int % 100
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None

    t_int = 0
    t_s = time_raw.strip()
    if t_s:
        try:
            t_int = max(0, int(t_s))
        except ValueError:
            t_int = 0
    hh = min(23, t_int // 10000)
    mm = min(59, (t_int // 100) % 100)
    ss = min(59, t_int % 100)
    return f"{year:04d}-{month:02d}-{day:02d}T{hh:02d}:{mm:02d}:{ss:02d}"


def _parse_float(tok: str) -> float:
    return float(tok.replace("D", "E").replace("d", "e"))


def _split_compact_field(lines: list[str]) -> tuple[int, list[str]]:
    """Parse compact `*FIELD nwords,v1,v2,...` possibly wrapped over multiple lines."""
    # Join lines with comma if previous line did not end with comma and next doesn't start with comma
    joined_parts: list[str] = []
    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        if joined_parts and not joined_parts[-1].endswith(",") and not s.startswith(","):
            joined_parts.append(",")
        joined_parts.append(s)
    joined = "".join(joined_parts)
    if not joined:
        return 0, []
    tokens = [t.strip() for t in joined.split(",")]
    try:
        nwords = int(tokens[0])
        values = tokens[1:]
    except ValueError:
        nwords = len(tokens)
        values = tokens
    return nwords, values


def _parse_dbf_field(field_name: str, fmt: str, lines: list[str]) -> tuple[int, list[str] | str]:
    """Parse a Fortran formatted `*DBF <FIELD> (<fmt>)` payload."""
    non_empty = [ln for ln in lines if ln.strip() != ""]
    if not non_empty:
        return 0, "" if field_name in _TEXT_DBF_FIELDS else []

    if field_name in _TEXT_DBF_FIELDS:
        first = non_empty[0].strip()
        # Usually line 0 is just the integer word count, or "<nwords> <text>"
        m = re.match(r"^(\d+)(?:\s+(.*))?$", first)
        if m:
            nwords = int(m.group(1))
            rest0 = (m.group(2) or "").strip()
            body_lines = ([rest0] if rest0 else []) + [ln.rstrip() for ln in non_empty[1:]]
            return nwords, "\n".join(body_lines).strip()
        return 0, "\n".join(ln.rstrip() for ln in non_empty).strip()

    # For MATS/REPL/REPS or numeric fields, tokenize whitespace (and commas if any)
    all_text = " ".join(ln.strip() for ln in non_empty)
    toks = [t for t in re.split(r"[\s,]+", all_text) if t]
    if not toks:
        return 0, []
    try:
        nwords = int(toks[0])
        vals = toks[1:]
    except ValueError:
        nwords = len(toks)
        vals = toks

    # Special case: Fortran A4 blocks without internal spaces (e.g. "FCAVAIR*")
    if field_name in _STRING_DBF_FIELDS and len(vals) < nwords and len(vals) == 1:
        blob = vals[0]
        if len(blob) == 4 * nwords:
            vals = [blob[4 * i : 4 * (i + 1)] for i in range(nwords)]
    return nwords, vals


@dataclass
class CargoRecord:
    """One parsed CARGO record (`*MATC` or `*GEOM`)."""

    section: str  # 'MATC' | 'GEOM'
    path: str  # Canonical path without update flag, e.g. '/AIR*', '/BEA*/CENC/DEL2', '/EMF1/-511.SDVG$LDG1'
    update_flag: str = "B"  # 'B' | 'C' | 'F' | 'W' | 'Z'
    valid_from: str | None = None  # ISO-8601 'YYYY-MM-DDTHH:MM:SS'
    inserted_at: str | None = None
    source_file: str = ""
    fields: dict[str, list[str] | str] = field(default_factory=dict)
    order: int = 0

    @property
    def is_sdvg(self) -> bool:
        return ".SDVG$" in self.path

    @property
    def sdvg_parent_and_name(self) -> tuple[str, str]:
        parent, dev = self.path.split(".SDVG$", 1)
        return parent, dev

    def get_floats(self, name: str) -> list[float] | None:
        val = self.fields.get(name)
        if val is None:
            return None
        if isinstance(val, str):
            toks = [t for t in re.split(r"[\s,]+", val.strip()) if t]
            return [_parse_float(t) for t in toks]
        return [_parse_float(t) for t in val if t != ""]

    def get_tokens(self, name: str) -> list[str] | None:
        val = self.fields.get(name)
        if val is None:
            return None
        if isinstance(val, str):
            return [t for t in re.split(r"[\s,]+", val.strip()) if t]
        return list(val)

    def get_text(self, name: str) -> str | None:
        val = self.fields.get(name)
        if val is None:
            return None
        if isinstance(val, str):
            return val
        return ",".join(val)


@dataclass
class CargoDatabase:
    """Merged CARGO records ready for conversion into LEPacy SQLite."""

    materials: dict[str, CargoRecord] = field(default_factory=dict)  # path ('/AIR*') -> record
    detg: dict[str, CargoRecord] = field(default_factory=dict)  # path ('/DELF', '/BEA*/...') -> record
    sdvg: dict[str, CargoRecord] = field(default_factory=dict)  # path ('/EMF1/-511.SDVG$LDG1') -> record
    calb_skipped: int = 0
    vp_skipped: int = 0
    source_files: list[str] = field(default_factory=list)


def _vp_matches(valid_from: str | None, vp: str | None) -> bool:
    if vp is None or valid_from is None:
        return True
    vp_norm = vp if "T" in vp else f"{vp}T23:59:59"
    return valid_from <= vp_norm


def _apply_record(store: dict[str, CargoRecord], rec: CargoRecord) -> None:
    """Merge a CARGO record into `store` respecting `.B/.C/.F/.W/.Z` update flags."""
    flag = rec.update_flag
    existing = store.get(rec.path)

    # Check precedence when multiple versions of the same path exist:
    # newer valid_from wins; ties break by inserted_at, then file/record order.
    if existing is not None:
        old_key = (existing.valid_from or "", existing.inserted_at or "", existing.order)
        new_key = (rec.valid_from or "", rec.inserted_at or "", rec.order)
        if new_key < old_key:
            return

    if flag == "W":
        # Withdraw this record
        store.pop(rec.path, None)
        return

    if flag == "Z":
        # Remove entire branch under rec.path; if record carries fields, replace root
        prefix = rec.path.rstrip("/") + "/"
        for k in [k for k in store if k.startswith(prefix)]:
            del store[k]
        if rec.fields:
            store[rec.path] = rec
        else:
            store.pop(rec.path, None)
        return

    if flag == "F" and existing is not None:
        # Field-level update: merge fields onto existing record
        merged_fields = dict(existing.fields)
        merged_fields.update(rec.fields)
        store[rec.path] = CargoRecord(
            section=rec.section,
            path=rec.path,
            update_flag=rec.update_flag,
            valid_from=rec.valid_from or existing.valid_from,
            inserted_at=rec.inserted_at or existing.inserted_at,
            source_file=rec.source_file,
            fields=merged_fields,
            order=rec.order,
        )
        return

    # .B (replace), .C (create/replace), or .F on new record
    store[rec.path] = rec


def parse_cargo_files(
    paths: Iterable[Path | str],
    *,
    vp: str | None = None,
) -> CargoDatabase:
    """Stream-parse one or more DELPHI CARGO `.asc` files into a merged `CargoDatabase`.

    Parameters
    ----------
    paths:
        Ordered list of `.asc` files (base snapshot first, then update overlays).
    vp:
        Optional validity point (`YYYY-MM-DD` or `YYYY-MM-DDTHH:MM:SS`). Records
        with `valid_from > vp` are skipped.
    """
    cdb = CargoDatabase()
    order = 0

    for raw_path in paths:
        p = Path(raw_path)
        cdb.source_files.append(str(p))

        cur_sec: str | None = None
        cur_path: str = ""
        cur_flag: str = "B"
        cur_dates_parsed = False
        cur_valid_from: str | None = None
        cur_inserted_at: str | None = None
        cur_raw_fields: list[tuple[str, str, str, list[str]]] = []  # (kind, name, fmt, lines)

        def flush_record() -> None:
            nonlocal order
            if cur_sec is None:
                return
            if cur_sec == "CALB":
                cdb.calb_skipped += 1
                return
            if not _vp_matches(cur_valid_from, vp):
                cdb.vp_skipped += 1
                return

            parsed_fields: dict[str, list[str] | str] = {}
            for kind, fname, ffmt, flines in cur_raw_fields:
                if kind == "DBF":
                    _, val = _parse_dbf_field(fname, ffmt, flines)
                    parsed_fields[fname] = val
                else:
                    _, vals = _split_compact_field(flines)
                    if fname == "COMG":
                        parsed_fields[fname] = ",".join(vals)
                    else:
                        parsed_fields[fname] = vals

            order += 1
            rec = CargoRecord(
                section=cur_sec,
                path=cur_path,
                update_flag=cur_flag,
                valid_from=cur_valid_from,
                inserted_at=cur_inserted_at,
                source_file=p.name,
                fields=parsed_fields,
                order=order,
            )
            if cur_sec == "MATC":
                _apply_record(cdb.materials, rec)
            elif cur_sec == "GEOM":
                if rec.is_sdvg:
                    _apply_record(cdb.sdvg, rec)
                else:
                    _apply_record(cdb.detg, rec)

        with p.open("r", encoding="latin-1", errors="replace") as fh:
            for raw_line in fh:
                line = raw_line.rstrip("\r\n")
                if line == "**":
                    flush_record()
                    cur_sec = None
                    cur_raw_fields = []
                    continue

                if cur_sec is None:
                    m_hdr = _HEADER_RE.match(line)
                    if m_hdr:
                        cur_sec = m_hdr.group(1)
                        raw_target = m_hdr.group(2)
                        m_flag = _UPDATE_FLAG_RE.match(raw_target)
                        if m_flag:
                            cur_path = m_flag.group(1)
                            cur_flag = m_flag.group(2)
                        else:
                            cur_path = raw_target
                            cur_flag = "B"
                        cur_dates_parsed = False
                        cur_valid_from = None
                        cur_inserted_at = None
                        cur_raw_fields = []
                    continue

                # Skip body of *CALB records quickly
                if cur_sec == "CALB":
                    continue

                if not cur_dates_parsed:
                    cur_dates_parsed = True
                    parts = [x.strip() for x in line.split(",")]
                    if len(parts) >= 2:
                        cur_valid_from = normalize_delphi_date(parts[0], parts[1])
                    if len(parts) >= 4:
                        cur_inserted_at = normalize_delphi_date(parts[2], parts[3])
                    continue

                m_dbf = _DBF_RE.match(line)
                if m_dbf:
                    cur_raw_fields.append(("DBF", m_dbf.group(1), m_dbf.group(2).strip(), []))
                    continue

                if line.startswith("*"):
                    m_fld = _FIELD_RE.match(line)
                    if m_fld:
                        fname = m_fld.group(1)
                        frest = (m_fld.group(2) or "").strip()
                        cur_raw_fields.append(("FLD", fname, "", [frest] if frest else []))
                    continue

                # Continuation line for the current *FIELD or *DBF block
                if cur_raw_fields:
                    cur_raw_fields[-1][3].append(line)

        # Flush if file didn't end with **
        flush_record()

    return cdb
