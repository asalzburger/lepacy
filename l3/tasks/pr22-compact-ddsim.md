# Task Artifact: PR #22 — l3-compact-ddsim

- **PR:** #22
- **Branch:** `l3-compact-ddsim`
- **Date:** 2026-12-21
- **Detector / Scope:** `l3` + repo-wide build/docs (`l3/compact/L3.xml`, `cmake/thislepacy.sh.in`, `cmake/run_l3_dd4hep_smoke.py`, `CMakeLists.txt`, `l3/README.md`, `README.md`, `l3/tasks/pr22-compact-ddsim.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Then, let's start the grand finale and let's complete the RING !!!

### Conversation Summary & Decisions
- Synced `main` (`ed7c269`, containing merged PR #21 `l3-dbl3-builder`) and branched `l3-compact-ddsim` to complete Phase 2 of `l3/PLAN.md` — bringing **all 4/4 LEP detectors (ALEPH, DELPHI, L3, OPAL)** online in DD4hep / Geant4 (`ddsim`)!
- Verified `LepacyGeometryBuilder` VolumeID depth indexing (`sens_d1` spans `1..10,734` for BGO crystals, requiring 15 bits for `d1`) and `LepacyDBReader` automatic latest-epoch selection when `tag` is omitted, enabling one `L3.xml` to work seamlessly across `l3_1999`, `l3_lep2`, `l3_1994`, and `l3_lep1` databases.
- Authored `l3/compact/L3.xml` with:
  - `world_side = 20000*mm`, `tracker_region_rmax = 505*mm`, `tracker_region_zmax = 520*mm` (enclosing `SMD` + `TEC` + `Z-Chamber`).
  - **11 dedicated per-subdetector EDM4hep readouts** (`<id>system:6,d1:15,d2:8,d3:6,d4:5</id>`): 6 trackers (`SMDHits`, `TECHits`, `SCNTHits`, `MUBHits`, `MUFHits`, `SLUMHits`) and 5 calorimeters with `<segmentation type="NoSegmentation"/>` (`BGOHits`, `EGAPHits`, `HCALHits`, `MUFTHits`, `LUMIHits`), plus `L3_Support` (`BP,STUB,MAGN`) loading the uniform `0.50 T` solenoid once.
- Updated `cmake/thislepacy.sh.in` (adding `l3/tools` to `PYTHONPATH` and exporting `LEPACY_L3_COMPACT`), added self-contained CTest `lepacy_dd4hep_l3_e2e` (`cmake/run_l3_dd4hep_smoke.py`), and registered it in `CMakeLists.txt`.
- Verified **9/9 CTest passed (100%)** in `8.31 s` (including `lepacy_dd4hep_l3_e2e`: `l3_lep2` build + `lepacy_dd4hep_check --expect-bz 0.5 --check-overlaps` with `0` overlaps + `geoPluginRun -input L3.xml -plugin DD4hep_DetectorCheck -geometry -structure`).
- Verified full Geant4 **`ddsim`** simulation on the **live CERN EOS `db/99` (`l3_1999.sqlite`)** detector:
  - Magnetic field: `B(0,0,0) = (0, 0, 0.5000) T`, `B(3756,0,0) = (0, 0, 0.5000) T` (inside MUB MM layer), `B(8500,0,0) = (0, 0, 0.0000) T` (outside yoke).
  - `40 × 45 GeV` isotropic $\mu^-$ + `20 × 45 GeV` forward luminosity $e^-$ (`0.030–0.060 rad`): **0 errors, 0 fatal exceptions, 0 duplicate VolumeIDs**, and real EDM4hep hits across **ALL 11/11** collections (`SMDHits: 43`, `TECHits: 450`, `BGOHits: 574`, `EGAPHits: 7`, `SCNTHits: 85`, `HCALHits: 1567`, `MUFTHits: 80`, `MUBHits: 1526`, `MUFHits: 995`, `LUMIHits: 3467`, `SLUMHits: 928`).
- Updated `l3/README.md` and top-level `README.md` documenting all 4 LEP detectors end-to-end.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #22)
- **Single-PR input tokens:** 57,553 uncached (+ 4,028,026 cache read = 4,085,579 total input)
- **Single-PR output tokens:** 15,035

- **Source:** Summed across 16 `PLANNER_RESPONSE` steps (steps 1987–2030) in the Antigravity session `transcript.jsonl` from the PR #22 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with Spack Python `3.14.10`
- **Spack Key4hep/DD4hep environment (`/Users/salzburg/Documents/work/externals/ci-dependencies`):**
  - `DD4hep` + `ROOT 6.40.04` + `Geant4` + `EDM4hep` + `CMake 4.4`
  - `ctest --output-on-failure` (**9/9 passed**, including `lepacy_dd4hep_l3_e2e` with `geoPluginRun` & 0 overlaps)
  - `ddsim` on live CERN EOS `l3_1999.sqlite` (`40 × 45 GeV` $\mu^-$ isotropic + `20 × 45 GeV` forward $e^-$; **11/11** EDM4hep hit collections populated, 0 errors)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
