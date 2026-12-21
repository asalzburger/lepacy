# Task Artifact: PR #9 — aleph-planning

- **PR:** #9
- **Branch:** `aleph-planning`
- **Date:** 2026-12-21
- **Detector / Scope:** `aleph` (`aleph/PLAN.md`, `aleph/README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Ok, next step, let us revive ALEPH in the similar manner

### Conversation Summary & Decisions
- Followed the repository planning-first workflow (`AGENTS.md`): created branch `aleph-planning` off `main` to produce a concrete, data-backed ALEPH → SQLite → DD4hep plan for sign-off before implementation PRs begin.
- Inspected `/cvmfs/aleph.cern.ch/reference/cvs/gal309/geom/` (26 Fortran files, ~200 KB) and `/cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf` (13.1 MB native little-endian IEEE BOS DAF) + `bankal.fmt` (1,331 bank format definitions):
  - Verified pure-Python decoding of `adbs314.daf` directly from BOS DAF header record 3 and 20 directory records (`3181`–`3200`), indexing **2,884** `(NAME, NR)` banks across **484** unique bank names — requiring zero Fortran/CERNLIB compilation.
  - Decoded the complete `ADBR` (`NR=0`) epoch table (**18** historical periods from `198900` / run 2001 through `200000` / run 53000) and measured LEP2 `AGGEAN` table sizes for `BP`, `IT`, `VD`, and `SI`.
  - Audited all GEANT3 shape primitives across both `AGGEAN` (`*VOL` banks) and all 26 `gal309/geom/*.F` routines: only **7** GEANT3 shapes are used (`TUBE`, `TUBS`, `PCON`, `BOX`, `TRD1`, `TRAP`, and 1 `PARA` volume `HBN2` in `aghcal.F`), with zero boolean solids — all mapping directly into the existing `common/schema/lepacy_db.sql` and `common/dd4hep/LepacySQLiteDetector` plugin.
  - Extracted the complete authoritative list of ALEPH sensitive volumes from `IAGSEN(IAGSLV, 1)` across `gal309/geom/*.F`, mapping cleanly to per-subdetector EDM4hep readout collections (`VDHits`, `ITCHits`, `TPCHits`, `ECALHits`, `HCALHits`, `MUONHits`, `LCALHits`, `SCALHits`, plus `SATRHits` for LEP1).
- Wrote `aleph/PLAN.md` and `aleph/README.md` detailing the 5-phase implementation roadmap (`aleph-bos-aggean` → `aleph-tpc-ecal` → `aleph-hcal-muons-lcal` → `aleph-compact-ddsim` → `aleph-validation`) and sign-off decisions.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #9)
- **Single-PR input tokens:** 72,255 uncached (+ 2,566,536 cache read = 2,638,791 total input)
- **Single-PR output tokens:** 22,086

- **Source:** Summed across 17 `PLANNER_RESPONSE` steps (steps 1085–1132) in the Antigravity session `transcript.jsonl` from the PR #9 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with system Python `3`
- **CVMFS mount:** `/cvmfs/aleph.cern.ch` (read-only inspection of `reference/cvs/gal309/geom/*.F`, `reference/dbase/bankal.fmt`, `reference/dbase/adbs314.epio`, and `i386_redhat42/dbase/adbs314.daf` via pure-Python `struct` probe)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
