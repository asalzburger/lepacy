# Task Artifact: PR #7 — ddsim-config

- **PR:** #7
- **Branch:** `delphi-ddsim-config`
- **Date:** 2026-12-18
- **Detector / Scope:** `delphi` (`delphi/compact/DELPHI.xml`) + `common/dd4hep/` (shared Geant4 disjoint-mother safeguard) + `README.md`

## Task (Prompt & Conversation)

### Verbatim User Prompts
> Nice, when running this through DD4hep - I get the following error though:
> `DDSim.Helper.ParticleHandler ERROR Attribute of tracker region missing in detector model module 'DDG4' has no attribute 'tracker_region_zmax'`
> `DDSim.Helper.ParticleHandler ERROR    make sure to specify the global constants tracker_region_zmax and tracker_region_rmax`

> Next one to fix:
> `*** G4Exception : GeomMgt0002`
> `      issued by : G4SmartVoxelHeader::BuildNodes()`
> `PANIC! - Overlapping daughter with mother volume.`
> `         Daughter physical volume HABS__0007_0`
> `         is entirely outside mother logical volume HABS !!`

### Conversation Summary & Decisions
- **Tracker region constants (`delphi/compact/DELPHI.xml`):**
  - Queried the exact DELPHI tracking and calorimeter envelopes in `/tmp/delphi_va0u.sqlite`: `OD` ends at `r = 2066 mm` (just inside `HPC` at `rmin = 2078 mm`), and `FCB1/2` ends at `|z| = 2830 mm` (just inside `EMF1/2` at `|z| = 2840 mm`).
  - Added `<constant name="tracker_region_rmax" value="2075*mm"/>` and `<constant name="tracker_region_zmax" value="2835*mm"/>` to `delphi/compact/DELPHI.xml` so `DDSim.Helper.ParticleHandler` links MC-truth sim-hits cleanly.
- **Root-cause diagnosis of `GeomMgt0002` (`HABS__0007_0` outside `HABS`):**
  - Ran a full-detector TGeo bounding-box containment audit over all `3,501` unique DELPHI volumes and `59,122` physical nodes.
  - Confirmed `HABS` (`/HAB*`) is the **only** volume in DELPHI with disjoint daughters (`18` disjoint daughters): in the historical DELPHI `cernsnap98a` database, `/HAB*` defined its mother solid as a 1-quadrant `POL4(nunits=6, phi=0..90°)` while placing all `24` full-ring sectors (`0001..0024`, shifted `(±10, ±10, 0) mm`) and `4` inter-quadrant iron spacers (`SP01..SP04`) directly inside `/HAB*`, tiling 100% of the barrel HCAL.
- **General Geant4-safe fix in `common/dd4hep/` (`LepacyGeometryBuilder` & `LepacySQLiteDetector`):**
  - Added an automatic, fast bounding-box disjoint-daughter check (`promote_disjoint_mothers`, default `true`, configurable via XML attribute `promote_disjoint_mothers="true|false"`): when any non-assembly mother volume has a daughter whose transformed bounding box is completely disjoint from the mother solid, the builder logs a clear warning and promotes that legacy container to a `dd4hep::Assembly` (`TGeoVolumeAssembly`).
  - Fixes `/HAB*` immediately even on existing SQLite DBs without losing any daughter geometry, and protects future ALEPH/OPAL/L3 conversions against the same legacy envelope quirk.
- **Verified full Geant4 / DDG4 simulation (`ddsim`) on the full 59,122-node DELPHI detector:**
  - Simulated `5` forward + `10` isotropic $4\pi$ `45 GeV` $\mu^-$ events in Geant4 `11.4.3` / DD4hep `1.38` with the `1.23 T` solenoid and EDM4hep output (`/tmp/delphi_ddsim_4pi.edm4hep.root`): **0 errors**, `2.33 s` startup, `~0.29 s/event`.
  - Added the `ddsim` command (and macOS SIP `python3 "$(which ddsim)"` note) to `README.md`.
  - Re-ran full `ctest` (`3/3` passed in `1.37 s`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #7)
- **Single-PR input tokens:** 520,413 uncached (+ 8,477,387 cache read = 8,997,800 total input)
- **Single-PR output tokens:** 18,959

- **Source:** Summed across 21 `PLANNER_RESPONSE` steps (steps 867–925) in the Antigravity session `transcript.jsonl` from the PR #7 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `edm4hep@1.2`, `sqlite@3.54.1`:
  - PyROOT bounding-box containment audit over all `3,501` DELPHI volumes (`59,122` nodes)
  - `ddsim --compactFile delphi/compact/DELPHI.xml --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform --numberOfEvents 10` (10/10 events succeeded, `~0.29 s/event`)
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`3/3` passed in `1.37 s`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
