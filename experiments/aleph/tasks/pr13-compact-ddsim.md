# Task Artifact: PR #13 — aleph-compact-ddsim

- **PR:** #13
- **Branch:** `aleph-compact-ddsim`
- **Date:** 2026-12-21
- **Detector / Scope:** `aleph` + shared `common/dd4hep/` & CMake/CTest (`aleph/compact/ALEPH.xml`, `common/dd4hep/`, `cmake/`, `CMakeLists.txt`, `aleph/README.md`, `README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Ok, continue with Phase 4 with ALEPH

### Conversation Summary & Decisions
- Synced `main` (containing merged PR #12 `aleph-hcal-muons-lcal`) and branched `aleph-compact-ddsim` to implement **Phase 4** of `aleph/PLAN.md`: DD4hep compact XML with per-subdetector EDM4hep sensitive readouts, CTest end-to-end smoke validation, and full Geant4 (`ddsim`) hit verification on 100% of ALEPH.
- Brought the shared `common/dd4hep/` cached-epoch loader, `subsystems`/`exclude_subsystems` filtering, `unwrap_root`, and `SensitiveDetector` readout attachment from PR #8 (`007201b`) into `common/dd4hep/` and extended `LepacyGeometryBuilder.cpp` to handle **nested transparent air envelopes** cleanly for all LEP detectors:
  - Added recursive `collectSubtreeRoots(...)` with `isTransparentContainer(...)` and `hasForeignSubsystemInSubtree(...)`, accumulating exact rigid transforms across intermediate non-sensitive Air/Vacuum/Assembly envelopes (`ALEF` → `CDET` → `{VDET, ITCR, TPCR}`, `ALEF` → `ECEA`/`ECEB` → `{ECPA/B, LCEA/B, SCAL}`, `ALEF` → `HCBL` → `HBAL` → `12× HBAR` → `{HBMO/HBME, MUB1}`, and `ALEF` → `HCEA`/`HCEB` → `{HCPA/B, EPBX}`) so nested subdetectors become non-overlapping top-level `DetElement`s (specifically keeping `MUB1` at `r = 4746 mm` completely overlap-free from `HBMO`/`HBME` `r ≤ 4684 mm`, while keeping non-air passive `EPBX__p1` cables intact inside `HCAL`).
  - Expanded `kDepthFieldNames` from `d1..d6` to `d1..d10` (100% backwards-compatible with DELPHI's 6-level `<id>`) to accommodate ALEPH `SCAL`'s 10-level sensitive hierarchy (`SCAL → STOP → SBOX → SLUM → SACT → SMOL/SMOD → SSEN → SSN1/2 → SKAP → SSIL`), and marked `ALEF` invisible with visible daughters in `getOrCreateSubsystemVis`.
- Created `aleph/compact/ALEPH.xml`:
  - `world_side = 16000*mm`, `tracker_region_rmax = 1845*mm`, `tracker_region_zmax = 2400*mm` (enclosing `CDET`: `VD`, `IT`, `TPC`, just inside `ECBL` `rmin = 1847 mm` and `ECPA` `|z| ≥ 2505 mm`).
  - Uniform 59-bit `<id>` bitfield (`system:6,d1:6,d2:8,d3:6,d4:6,d5:5,d6:5,d7:5,d8:4,d9:5,d10:3`) across **8 dedicated per-subdetector EDM4hep readouts**:
    - Trackers (`SimTrackerHitCollection`): `VDHits`, `ITCHits`, `TPCHits`, `MUONHits`
    - Calorimeters (`SimCalorimeterHitCollection`, with `<segmentation type="NoSegmentation"/>`): `ECALHits`, `HCALHits`, `LCALHits`, `SCALHits`
  - 8 active `<detector>` entries (`VD`, `IT`, `TPC`, `ECAL`, `LCAL`, `SCAL`, `HCAL`, `MUON`, `load_field="false"`) + 1 passive `<detector id="30" name="ALEPH_Support" subsystems="BP,CO,QU" load_field="true"/>` loading the `1.5 T` solenoid exactly once.
- Updated `cmake/thislepacy.sh.in` (adds `aleph/tools` to `PYTHONPATH` and exports `LEPACY_ALEPH_COMPACT`), added self-contained CTest `lepacy_dd4hep_aleph_e2e` (`cmake/run_aleph_dd4hep_smoke.py` + `CMakeLists.txt`), and updated `aleph/README.md` and top-level `README.md`.
- Verified **5/5 CTest tests passing**, `DD4hep_DetectorCheck -geometry -structure` clean (`8,257` nodes / `465` volume UIDs, `~5 ms` total build), `B(0,0,0) = (0.0000, 0.0000, 1.5000) T` (`0.0000 T` at `z = 4000 mm`), and full **`ddsim`** Geant4 simulation on `/tmp/aleph_2000_full.sqlite` (`4,065` sensitive volume paths, **0 fatal errors / 0 duplicate VolumeIDs / 0 overlaps**, **8/8 EDM4hep hit collections populated at exact physical ALEPH coordinates**):
  - **20 isotropic $4\pi$ `45 GeV` $\mu^-$ events (`/tmp/aleph_hits_4pi.edm4hep.root`):**
    - `VDHits`: `300` hits (`16/20` evts, `280` cellIDs, `r = [62.6, 112.5] mm`, `|z| = [5.6, 180.2] mm`)
    - `ITCHits`: `135` hits (`18/20` evts, `1` cellID, `r = [128.6, 285.5] mm`, `|z| = [16.9, 925.7] mm`)
    - `TPCHits`: `757` hits (`18/20` evts, `2` cellIDs, `r = [317.8, 1758.8] mm`, `|z| = [4.2, 2199.7] mm`)
    - `ECALHits`: `70` hits (`17/20` evts, `56` cellIDs, `r = [1381.4, 2234.9] mm`, `|z| = [0.0, 2900.6] mm`)
    - `HCALHits`: `386` hits (`19/20` evts, `328` cellIDs, `r = [0.0, 4613.7] mm`, `|z| = [0.0, 4723.0] mm`)
    - `MUONHits`: `90` hits (`17/20` evts, `24` cellIDs, `r = [1590.4, 5644.7] mm`, `|z| = [438.2, 5390.1] mm` — including `5` unwrapped inner barrel `MUB1` hits at `r = 4711–4794 mm`, `23` outer barrel `MUB2` hits, `62` endcap/middle-angle hits)
    - `LCALHits`: `7` hits (`3/20` evts, `6` cellIDs, `|z| = [2794.6, 2973.1] mm`)
    - `SCALHits`: `12` hits (`1/20` evts, `12` cellIDs, `|z| = [2504.0, 2614.6] mm`)
  - **10 forward-cone (`theta = 0.03–0.12 rad`) `45 GeV` $\mu^-$ events (`/tmp/aleph_hits_fwd.edm4hep.root`):**
    - `LCALHits`: `21` hits in `10/10` events (`|z| = [2794.6, 2973.1] mm`)
    - `SCALHits`: `24` hits in `2/10` events (`24` unique silicon layers, `|z| = [2503.1, 2614.6] mm`)

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #13)
- **Single-PR input tokens:** 144,663 uncached (+ 3,775,292 cache read = 3,919,955 total input)
- **Single-PR output tokens:** 45,451

- **Source:** Summed across 26 `PLANNER_RESPONSE` steps (steps 1378–1458) in the Antigravity session `transcript.jsonl` from the PR #13 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`, system Python `3`, and Spack Python `3.14.10`
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `edm4hep@1.2`, `podio@1.9`, `sqlite@3.54.1`, `cmake@4.4`:
  - `cmake -S lepacy -B /tmp/lepacy_root_build && cmake --build /tmp/lepacy_root_build -j`
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`5/5` passed in `2.03 s`)
  - `ALEPH_SQLITE_DB=/tmp/aleph_2000_full.sqlite geoPluginRun -input aleph/compact/ALEPH.xml -plugin DD4hep_DetectorCheck -geometry -structure`
  - `ALEPH_SQLITE_DB=/tmp/aleph_2000_full.sqlite python3 "$(which ddsim)" --compactFile aleph/compact/ALEPH.xml ...` (`20` isotropic $4\pi$ + `10` forward-cone `45 GeV` $\mu^-$ events)
  - `podio.root_io.Reader` EDM4hep hit inspection + `dd4hep.Detector` magnetic field verification
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
