# Task Artifact: PR #21 — l3-dbl3-builder

- **PR:** #21
- **Branch:** `l3-dbl3-builder`
- **Date:** 2026-12-21
- **Detector / Scope:** `l3` (`l3/tools/l3geo2db/`, `l3/tests/test_l3geo2db.py`, `l3/README.md`, `l3/tasks/pr21-dbl3-builder.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> PR20 is merged, go on with the plan

### Conversation Summary & Decisions
- Synced `main` (`4ad242b`, containing merged PR #20 `l3-dbl3-plan`) and created branch `l3-dbl3-builder` to implement Phase 1 of `l3/PLAN.md`.
- Inspected the full float payloads of the live CERN EOS L3 DBL3/RZ banks (`/Users/salzburg/eos/experiment/l3/castor2015/db/99/{ecal,hcal,much,vsmd,flum}`), confirming exact layouts:
  - `ecal`: `/DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA,PHI}` (24±24 barrel crystal rings + 17 endcap rings) and `/DBEC/EGAP/GEOM` (`AMP`, 288 floats = 96 `(R, θ, φ)` bricks).
  - `hcal`: `/DBHC/HCBAR/HCBGEOM/RINGGEOM` (`BASE`, 56 floats = 9 barrel ring survey tuples `z ∈ [-2103.8, +2108.8] mm`) + `BARPOS` (`(-1.1, -0.8, +2.2) mm`).
  - `much`: `/DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER` (`BUFF`, 40 floats = exact `MI/MM/MO` optical survey radii `2730.0 / 3756.0 / 5225.0 mm` AND tangential half-widths `±812`, `101.5..1319.5`, `101.5..1928.5 mm`) + `/DBMU/CONSTANT/FB/GEOCHAM/1` (`r_in = 1380 mm`, `L = 2988.8 mm`).
  - `vsmd`: `/DBVS/ALIGNMENT/ALPAR/1` (`APAR`, 6-DOF SMD alignment).
  - `flum`: `/DBFL/SILICON/GEOMETRY/1` (`z = 2700 mm`, `11.25°` 32-sector pitch) + `/DBFL/BGO/SURVEY/1` (`r_in = 68 mm`, `z = -2868.38 mm`).
- Implemented the pure-Python `l3/tools/l3geo2db/` package (`dbl3_rz.py`, `materials.py`, `subdetectors.py`, `converter.py`, `cli.py`, `__main__.py`):
  - Zero-dependency CERNLIB ZEBRA RZ Exchange-mode reader supporting multi-record directories, 6-bit packed names, cross-record `IREC2` continuation banks, and ZEBRA bank header + IEEE-754 decoding.
  - Overlap-free, heavily deduplicated builders for all **11 active L3 subdetectors** (`SMD`, `TEC` + Z-chamber, `BGO` 7,680 barrel + 3,054 endcap = 10,734 pointing crystals, `EGAP`, `SCNT`, `HCAL` 9×16 uranium/PWC barrel + 3-ring endcaps, `MUFT` 8 octants, `MUB` 2×8 octants at DBL3 survey radii, `MUF` 96 chambers, `SLUM` 3-layer Si, `LUMI` 2×304 BGO crystals), 3 passive envelopes (`BP`, `STUB`, octagonal `MAGN` coil/yoke/doors), DBL3 alignments, and the uniform `0.50 T` solenoid (`r_max = 5930 mm`, `|z| ≤ 5800 mm`).
  - Supports both live EOS DBL3 mode (`--dbl3-dir`) and offline `--mode parametric` (`lep2`, `1994`, `lep1`).
- Added self-contained unit tests in `l3/tests/test_l3geo2db.py` (including a synthetic ZEBRA RZ Exchange-mode binary writer testing multi-directory walking, cross-record continuation banks, live extractor round-trip, proper `det(R)=+1` rotations on all 12,419 placements, and `lep2`/`1994`/`lep1` schema validation with 0 errors and 0 warnings).
- Verified live CERN EOS `db/99` (`l3_1999.sqlite`, 10/10 DBL3 banks, 225 unique volumes → 12,419 placements, 31,930 TGeo nodes) and `db/94` (`l3_1994.sqlite`, 8/8 banks, 31,786 TGeo nodes) in C++ `lepacy_dd4hep_check --experiment l3 --expect-bz 0.5 --check-overlaps`: caught and resolved 3 corner clearances (`MUFT_OCT`/`STUB_TUBE`, `HCAL_BAR_MOD`/`MUFT_OCT`, `BGO_EC_R00`/`EGAP_MOD`), achieving **0 illegal overlaps/extrusions (>0.1 mm)** on BOTH `l3_1999` and `l3_1994`, origin in `/world_volume_1/L3_HALL_0/BP_VAC_0`, `B(0,0,0) = (0, 0, 0.5) T`, and **8/8 CTest passed (100%)** including `lepacy_python_l3`.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #21)
- **Single-PR input tokens:** 137,008 uncached (+ 3,304,919 cache read = 3,441,927 total input)
- **Single-PR output tokens:** 70,843

- **Source:** Summed across 19 `PLANNER_RESPONSE` steps (steps 1907–1970) in the Antigravity session `transcript.jsonl` from the PR #21 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with system Python `3` & Spack Python `3.14.10`
- **CERN EOS mount:** `/Users/salzburg/eos/experiment/l3/castor2015/db/{99,94}`
- **Spack Key4hep/DD4hep environment (`/Users/salzburg/Documents/work/externals/ci-dependencies`):**
  - `DD4hep` + `ROOT 6.40.04` + `Geant4` + `CMake 4.4`
  - `lepacy_dd4hep_check --check-overlaps --expect-bz 0.5` on live EOS `l3_1999.sqlite` & `l3_1994.sqlite` (0 overlaps)
  - `ctest --output-on-failure` (8/8 passed)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
