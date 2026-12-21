# Task Artifact: PR #18 — opal-compact-ddsim

- **PR:** #18
- **Branch:** `opal-compact-ddsim`
- **Date:** 2026-12-21
- **Detector / Scope:** `opal` + shared `common/dd4hep/` & CMake/CTest (`opal/compact/OPAL.xml`, `common/dd4hep/src/LepacyGeometryBuilder.cpp`, `cmake/`, `CMakeLists.txt`, `opal/README.md`, `README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Hop on with Phase 2 then

### Conversation Summary & Decisions
- Synced `origin/main` (`e94ea73`, containing merged PR #16 `opal-zebra-converter`) into an isolated worktree on branch `opal-compact-ddsim` (leaving the user's `lepacy-github-pages` + `docs/site/` working tree untouched) to implement **Phase 2** of `opal/PLAN.md`.
- Extended the shared C++ DD4hep builder (`common/dd4hep/src/LepacyGeometryBuilder.cpp`) with three general, mathematically exact improvements benefiting all LEP detectors:
  1. **Gas transparent containers:** Included `mat.state == "gas"` in `isTransparentContainer(...)` so OPAL's pressurized 4-bar Argon vessels (`C`, `CC`, `CCP-`) unwrap cleanly into separate non-overlapping `CV`, `CJ`, and `CZ` `DetElement`s (while each chamber retains its own `4 Bar OPAL Gas` / `VERT GAS` material), and hid root `OPAL` in `getOrCreateSubsystemVis`.
  2. **Geant4 `G4Trap` legacy sanitization:** Clamped zero-width wedge edges (`EEE6`, `EEE8`, `EET5`) to `>= 1e-3 mm` (`1 µm`) and projected legacy 32-bit float side-face coplanarity drift (`EBPB_sol__s1..s15`, `~1e-5` slope drift) to exact coplanarity (`< 0.5 µm` shift).
  3. **Exact reflection factorization ($M = R_+ S_z^\sigma$):** Factored every `det = -1` reflection transform (574 placements in OPAL, e.g. `-z` endcap via `ROTM#2 = diag(1, 1, -1)`) into a pure proper rotation ($\det(R_+) = +1$) plus an exact Z-reflection pushed into solids and child transforms — completely eliminating `G4ReflectionFactory` path mismatches inside `TGeoVolumeAssembly` in DD4hep's `Geant4VolumeManager`.
- Created `opal/compact/OPAL.xml`:
  - `world_side = 20000*mm`, `tracker_region_rmax = 2005*mm`, `tracker_region_zmax = 2400*mm`.
  - Uniform 54-bit `<id>` (`system:6,d1:10,d2:11,d3:8,d4:6,d5:5,d6:4,d7:4`) across **17 dedicated per-subdetector EDM4hep readouts**:
    - Trackers (`SimTrackerHitCollection`, 8): `SIHits`, `CVHits`, `CJHits`, `CZHits`, `TBHits`, `TEHits`, `MBHits`, `MEHits`
    - Calorimeters (`SimCalorimeterHitCollection` with `<segmentation type="NoSegmentation"/>`, 9): `PBHits`, `PEHits`, `EBHits`, `EEHits`, `HBHits`, `HEHits`, `HPHits`, `FDHits`, `SWHits`
  - Passive support & single `0.435 T` warm solenoid loader: `OPAL_Support` (`BP,CO,OPAL`, `load_field="true"`).
- Updated `cmake/thislepacy.sh.in` (`opal/tools` on `PYTHONPATH`, `LEPACY_OPAL_COMPACT`), added self-contained CTest `lepacy_dd4hep_opal_e2e` (`cmake/run_opal_dd4hep_smoke.py` + `CMakeLists.txt`), and updated `opal/README.md` & root `README.md`.
- Verified **7/7 CTest tests passed** (`3.26 s`, covering `common`, `delphi`, `aleph`, and `opal`), `DD4hep_DetectorCheck -geometry -structure` clean (`84,754` nodes / `659` volume UIDs), `B(0,0,0) = (0.0000, 0.0000, 0.4350) T` (`0.0000 T` at `z = 3500 mm`), and full **`ddsim`** Geant4 simulation on `/tmp/opal_fullg142.sqlite` (`49,250` sensitive volume paths, **0 fatal errors / 0 duplicate VolumeIDs / 0 bad paths**, **17/17 EDM4hep hit collections populated at exact physical OPAL coordinates**):
  - **30 isotropic $4\pi$ `45 GeV` $\mu^-$ events (`/tmp/opal_hits_4pi.edm4hep.root`):** `SIHits` (66 hits, `r=60.1–77.8 mm`), `CVHits` (205, `r=89.2–221.7 mm`), `CJHits` (1,528, `r=240.7–1844.6 mm`), `CZHits` (3, `r=1882–1897 mm`), `TBHits` (5, `r=2338–2386 mm`), `TEHits` (7, `|z|=2109–2330 mm`), `PBHits` (43), `PEHits` (4, `|z|=2188–2209 mm`), `EBHits` (91, `r=2618–2849 mm`), `EEHits` (63, `|z|=2430–2686 mm`), `HBHits` (116, `r=3368–4368 mm`), `HEHits` (25, `|z|=4283–5228 mm`), `HPHits` (100, `|z|=3133–3943 mm`), `MBHits` (121, `r=4690–5683 mm`), `MEHits` (59, `|z|=5377–6231 mm`), `FDHits` (145, `|z|=2063–3050 mm`), `SWHits` (19, `|z|=2408–2542 mm`).
  - **15 forward-cone (`0.025–0.16 rad`) `45 GeV` $\mu^-$ events (`/tmp/opal_hits_fwd.edm4hep.root`):** `FDHits` (`468` hits in `15/15` evts), `SWHits` (`95` hits in `5/15` evts), `EEHits` (`31` hits in `8/15` evts), `HPHits` (`27` hits in `7/15` evts).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #18)
- **Single-PR input tokens:** 122,100 uncached (+ 9,759,965 cache read = 9,882,065 total input)
- **Single-PR output tokens:** 47,953

- **Source:** Summed across 27 `PLANNER_RESPONSE` steps (steps 1656–1724) in the Antigravity session `transcript.jsonl` from the PR #18 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`, Spack `ci-dependencies` (`dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `edm4hep@1.2`, `podio@1.9`, `sqlite@3.54.1`, `cmake@4.4`, Python `3.14.10`):
  - `cmake -S lepacy-opal-p2 -B /tmp/lepacy_opal_build && cmake --build /tmp/lepacy_opal_build -j`
  - `ctest --test-dir /tmp/lepacy_opal_build --output-on-failure` (`7/7` passed in `3.26 s`)
  - `OPAL_SQLITE_DB=/tmp/opal_fullg142.sqlite geoPluginRun -input opal/compact/OPAL.xml -plugin DD4hep_DetectorCheck -geometry -structure`
  - `OPAL_SQLITE_DB=/tmp/opal_fullg142.sqlite python3 "$(which ddsim)" --compactFile opal/compact/OPAL.xml ...` (`30` isotropic $4\pi$ + `15` forward-cone `45 GeV` $\mu^-$ events)
  - `podio.root_io.Reader` 17-collection EDM4hep hit inspection + `dd4hep.Detector` magnetic field verification
- **Git:** `git version 2.54.0 (Apple Git-157)` — isolated worktree, commit, push, cleanup
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
