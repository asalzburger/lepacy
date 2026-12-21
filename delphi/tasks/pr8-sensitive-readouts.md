# Task Artifact: PR #8 — sensitive-readouts

- **PR:** #8
- **Branch:** `delphi-sensitive-readouts` (stacked on `delphi-ddsim-config`)
- **Date:** 2026-12-21
- **Detector / Scope:** `delphi` (`delphi/tools/cargo2db/converter.py`, `delphi/compact/DELPHI.xml`, `delphi/tests/test_cargo2db.py`) + `common/dd4hep/` (shared cached epoch loading, subsystem filtering, `unwrap_root`, and DD4hep sensitive detector / readout attachment) + `cmake/run_dd4hep_smoke.py`

## Task (Prompt & Conversation)

### Verbatim User Prompts
> Quick check: are the necessary DD4hep elements declared sensitve such that the ddsim will produce hits in them ?

> I would like to have per-subdetector readout collections

### Conversation Summary & Decisions
- **Audit of sensitive tagging in SQLite & DD4hep builder:**
  - Verified that previously `cargo2db` wrote `is_sensitive = 0` on all logical volumes, `LepacyGeometryBuilder` did not call `vol.setSensitiveDetector(sens)` or `pv.addPhysVolID(...)`, and `delphi/compact/DELPHI.xml` had no `<readouts>` block — so `ddsim` ran Geant4 transport without producing any hit collections.
- **Per-subdetector sensitivity classification (`delphi/tools/cargo2db/converter.py`):**
  - Audited active materials and volume paths across all DELPHI subsystems and implemented `_classify_delphi_sensitivity(subsystem, path, material_name, has_children)` tagging **2,364** sensitive logical volumes (**23,471** sensitive physical placements) across all **20** active DELPHI subdetector families:
    - **13 Tracker / PID / Timing / Muon families (`sensitive_type="tracker"` → `edm4hep::SimTrackerHitCollection`):** `VD` (`SI**`), `ID` (leaf `GASV` in `IDCO`/`ARM5`), `TPC` (`ARM2`), `OD` (`ODA2`), `FCA` (`FCA1/2` `GASM`), `FCB` (`FCB1/2` `FBPA`), `RIB` (leaf `FREG`/`LFRE`), `RIF` (`RIF1/2` leaf `DFGA`/`FREG`/`LFRE`), `TOF` (`SCIN`), `HOF` (`HOF2` `SCIN`), `MUB` (`MUB1..3` `MBGM`), `MUF` (`MUF1..4` `MFGM`), `MUS` (`TUBE`).
    - **7 Calorimeter families (`sensitive_type="calorimeter"` → `edm4hep::SimCalorimeterHitCollection`):** `HPC` (`HPAV` depth 2 + `SCTL`), `EMF` (`EMF1/2` leaf `EMAV`), `HAB` (`TUBE`), `HAF` (`HAF3/4` `TUBE`), `STC` (leaf `HOAV`/`SI**`), `LUM` (`LUM1..4` `LSI*`), `TAG` (`TAG1/2` `SCIN`).
  - Added sensitivity assertions to `delphi/tests/test_cargo2db.py`.
- **Shared DD4hep multi-subdetector & sensitive-readout builder (`common/dd4hep/`):**
  - Added thread-safe process-local `loadEpochCached()` in `LepacyDBReader` so all 21 `<detector>` entries in `DELPHI.xml` read the SQLite DB **once**.
  - Added `subsystems`, `exclude_subsystems`, `unwrap_root`, `sens`, and `sensitive_type_override` options to `LepacyGeometryBuilder` and `LepacySQLiteDetector`:
    - Unwraps `/DELF` (`unwrap_root="true"`) so each subdetector is a first-class DD4hep `DetElement` placed directly under `world` (placing a lightweight empty `dd4hep::Assembly` when a partial/mini DB omits that subdetector).
    - Attaches `dd4hep::SensitiveDetector` (`vol.setSensitiveDetector(sens_)`, `sens_.setType("tracker" | "calorimeter")`) and assigns **1-based** monotonic `PlacedVolume::addPhysVolID("d1".."d6", idx)` on sensitive branches only — avoiding any `CellID` collision even for nested sensitive volumes (such as `HPC` `HPAV` containing `TRGP` `SCTL`), while preserving full `Volume` deduplication across passive and repeated sensitive subtrees.
    - Checks `TGeoManager::GetVolume()` when allocating unique volume names and seeds `next_medium_id_` from `TGeoManager::GetListOfMedia()` across multiple `<detector>` calls.
- **Per-subdetector compact XML (`delphi/compact/DELPHI.xml`) & smoke test (`cmake/run_dd4hep_smoke.py`):**
  - Defined 20 dedicated `<readout>` collections (`VDHits`, `IDHits`, `TPCHits`, `ODHits`, `FCAHits`, `FCBHits`, `RIBHits`, `RIFHits`, `TOFHits`, `HOFHits`, `MUBHits`, `MUFHits`, `MUSHits`, `HPCHits`, `EMFHits`, `HABHits`, `HAFHits`, `STCHits`, `LUMHits`, `TAGHits`) with `<id>system:6,d1:10,d2:10,d3:10,d4:10,d5:10,d6:7</id>` (63 bits; DELPHI max sensitive depth is 6 and max fanout is 145) and `<segmentation type="NoSegmentation"/>` on all 7 calorimeter readouts (preventing DD4hep's unsegmented `cm`/`mm` 10× position mismatch).
  - Placed 20 active `<detector>` entries (`load_field="false"`) plus 1 passive `DELPHI_Support` entry (`exclude_subsystems="..."`, `load_field="true"` so the `1.23 T` solenoid is loaded exactly once).
  - Updated `cmake/run_dd4hep_smoke.py` to run `DD4hep_DetectorCheck` across all detectors in `DELPHI.xml`.
- **End-to-end verification in Geant4 / DDG4 (`ddsim`):**
  - Verified `B(0, 0, 0) = (0.0000, 0.0000, 1.2300) T` from `DELPHI.xml` (loaded once).
  - Simulated 20 isotropic $4\pi$ `45 GeV` $\mu^-$ events (`~0.14 s/event`, 0 errors) + 10 forward-cone (`5–15 mrad`) `45 GeV` $\mu^-$ events (with `--enableDetailedShowerMode`): **all 20/20** per-subdetector EDM4hep collections produced real physical hits (`VDHits`: 93, `IDHits`: 202, `TPCHits`: 328, `ODHits`: 120, `FCAHits`: 29, `FCBHits`: 82, `RIBHits`: 71, `RIFHits`: 9, `HPCHits`: 33, `EMFHits`: 18, `HABHits`: 169, `HAFHits`: 97, `TOFHits`: 58, `HOFHits`: 7, `MUBHits`: 58, `MUFHits`: 49, `MUSHits`: 4, `STCHits`: 43, `TAGHits`: 1, plus `LUMHits`: 15 in the forward-cone run).
  - Re-ran full `ctest` (`3/3` passed in `1.20 s`) and Python unit tests (`7/7` common + `8/8` delphi).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #8)
- **Single-PR input tokens:** 1,097,851 uncached (+ 4,804,491 cache read = 5,902,342 total input)
- **Single-PR output tokens:** 60,505

- **Source:** Summed across 37 `PLANNER_RESPONSE` steps (steps 944–1051) in the Antigravity session `transcript.jsonl` from the PR #8 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`, Python `3.14` (Spack) & system Python `3`
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `edm4hep@1.2`, `podio@1.9`, `sqlite@3.54.1`:
  - `python3 -m unittest discover` (`common/tests`: 7/7 passed; `delphi/tests`: 8/8 passed)
  - `cmake --build /tmp/lepacy_root_build -j 4` & `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`3/3` passed in `1.20 s`)
  - `ddsim --compactFile delphi/compact/DELPHI.xml --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform --numberOfEvents 20` (`5.12 s` total, `~0.14 s/event`, 19/20 collections hit)
  - `ddsim --compactFile delphi/compact/DELPHI.xml --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.thetaMin "0.005*rad" --gun.thetaMax "0.015*rad" --numberOfEvents 10 --enableDetailedShowerMode` (`LUMHits`: 15 hits verified, completing 20/20 collections)
  - `podio.root_io.Reader` inspection of EDM4hep hit collections and `dd4hep.Detector` verification of `B(0,0,0) = 1.2300 T`
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
