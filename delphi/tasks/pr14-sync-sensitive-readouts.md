# Task Artifact: PR #14 — delphi-sync-sensitive-readouts

- **PR:** #14
- **Branch:** `delphi-sync-sensitive-readouts` (stacked cleanly on `aleph-compact-ddsim` / PR #13 so there are zero merge conflicts and both DELPHI & ALEPH pass CTest together)
- **Date:** 2026-12-21
- **Detector / Scope:** `delphi` (`delphi/compact/DELPHI.xml`, `delphi/tools/cargo2db/converter.py`, `delphi/tests/test_cargo2db.py`, `delphi/tasks/pr8-sensitive-readouts.md`, `cmake/run_dd4hep_smoke.py`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Zes, make a small PR to fix the DELPHI part, then we move on to OPAL

### Conversation Summary & Decisions
- PR #8 (`delphi-sensitive-readouts`, commit `007201b`) had previously been merged into `delphi-ddsim-config` instead of `main`. PR #13 (`aleph-compact-ddsim`) brought the shared `common/dd4hep/` changes onto `main`; this follow-up PR brings the remaining 5 DELPHI-specific files from `007201b` cleanly onto `aleph-compact-ddsim` → `main`:
  - `delphi/compact/DELPHI.xml`: 20 dedicated per-subdetector EDM4hep `<readout>` + `<detector>` entries (`VD`, `ID`, `TPC`, `OD`, `FCA`, `FCB`, `RIB`, `RIF`, `HPC`, `EMF`, `HAB`, `HAF`, `TOF`, `HOF`, `MUB`, `MUF`, `MUS`, `STC`, `LUM`, `TAG`) + `DELPHI_Support` (`1.23 T` solenoid loaded once).
  - `delphi/tools/cargo2db/converter.py`: marks all 20 DELPHI active subdetectors sensitive (`tracker` / `calorimeter`) in SQLite.
  - `delphi/tests/test_cargo2db.py`: unit test assertions for DELPHI sensitive marking.
  - `cmake/run_dd4hep_smoke.py`: drops legacy `-name DELPHI` flag so `DD4hep_DetectorCheck` validates all 21 DELPHI subdetectors in `DELPHI.xml`.
  - `delphi/tasks/pr8-sensitive-readouts.md`: preserves original PR #8 provenance record on `main`.
- Verified backwards-compatibility with the generalized `common/dd4hep/src/LepacyGeometryBuilder.cpp` (recursive transparent-container unwrapping + `d1..d10`):
  - **CTest:** `5/5` passed in `2.17 s` (both DELPHI 20-readout `lepacy_dd4hep_mini_e2e` and ALEPH 8-readout `lepacy_dd4hep_aleph_e2e`).
  - **Full DELPHI `va0u` `ddsim` check (5 isotropic `45 GeV` $\mu^-$ events on `/tmp/delphi_va0u.sqlite`):** `Geant4VolumeManager` populated `23,471` sensitive path entries with **0 errors / 0 duplicate VolumeIDs**, producing hits in **19/20** active DELPHI EDM4hep collections (`VDHits`, `IDHits`, `TPCHits`, `ODHits`, `FCAHits`, `FCBHits`, `RIBHits`, `RIFHits`, `HPCHits`, `EMFHits`, `HABHits`, `HAFHits`, `TOFHits`, `HOFHits`, `MUBHits`, `MUFHits`, `MUSHits`, `STCHits`, `TAGHits`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #14)
- **Single-PR input tokens:** 21,396 uncached (+ 1,063,858 cache read = 1,085,254 total input)
- **Single-PR output tokens:** 4,291

- **Source:** Summed across 8 `PLANNER_RESPONSE` steps (steps 1478–1499) in the Antigravity session `transcript.jsonl` from the PR #14 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with Spack `ci-dependencies` (`dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `edm4hep@1.2`, `podio@1.9`, `sqlite@3.54.1`):
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`5/5` passed in `2.17 s`)
  - `DELPHI_SQLITE_DB=/tmp/delphi_va0u.sqlite python3 "$(which ddsim)" --compactFile delphi/compact/DELPHI.xml ...` (5 isotropic `45 GeV` $\mu^-$ events)
  - `podio.root_io.Reader` hit collection verification
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
