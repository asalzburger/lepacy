# Task Artifact: PR #5 — dd4hep-builder

- **PR:** #5
- **Branch:** `lepacy-dd4hep-builder`
- **Date:** 2026-12-18
- **Detector / Scope:** `lepacy` (`common/dd4hep/` — shared across ALEPH, DELPHI, L3, OPAL; plus `delphi/compact/DELPHI.xml`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Done. Let us start with the common DD4hep builder, DD4hep/Geant4 performs best if identical volumes are constructed once and then placed repeatadly - keep runtime in mind as well when writing the DD4hep code.

### Conversation Summary & Decisions
- Designed and implemented the shared C++17 DD4hep geometry & magnetic-field builder under `common/dd4hep/` with runtime speed and Geant4/TGeo volume reuse as first-class constraints:
  - **Bulk SQLite reader (`LepacyDBReader.h/.cpp`):** Read-only `mmap` connection + 7 flat prepared SQLite queries (zero N+1 queries) loading an epoch (`experiment`, `tag`, `mode`, optional `subsystems` filter) into pre-sized C++ hash tables in **~14 ms** for the entire DELPHI detector.
  - **Structural Solid & bottom-up Volume deduplication (`LepacyGeometryBuilder.h/.cpp`):**
    - Deduplicates identical primitive solids `(shape_type, canonical_params_json)` and boolean trees `(op, left_id, right_id, quantized_transform)` so every unique `dd4hep::Solid` (`TGeoShape`) is constructed **once** (covering all 16 canonical `lepacy_db` shape types).
    - Performs post-order bottom-up structural deduplication of `dd4hep::Volume`s keyed by `(is_assembly, solid_id, material_id, sensitivity, subsystem_family, sorted_children[(child_vol_id, quantized_transform)])`, merging identical leaves and identical sub-assemblies (including across symmetric endcaps like `EMF1`/`EMF2`, `FCA1`/`FCA2`, `RIF1`/`RIF2`) into single `TGeoVolume` / `G4LogicalVolume` templates placed repeatedly. Both `deduplicate_solids` and `deduplicate_volumes` are enabled by default and toggleable via XML attributes / CLI flags.
    - Skips empty `DUMY` assemblies (`176` in DELPHI) so `TGeoVolumeAssembly` and Geant4 never receive zero-daughter assemblies.
    - Sanitizes TGeo/DD4hep solid and volume names (`*` → `S`, `-` → `M`) so `TGeoCompositeShape` boolean formulas never encounter operator characters in DELPHI names.
    - Dispatches placements by transform specialization: `TGeoIdentity` (zero matrix allocation) → `Position` (`TGeoTranslation`) → `Rotation3D` → full `Transform3D`.
    - Lazily constructs only materials referenced by the selected subsystems (with automatic `TGeoElementTable::BuildDefaultElements()` and Geant4-safe vacuum handling), and registers `SolenoidField` / `ConstantField` magnetic fields.
  - **Compact XML plugin & compact wrapper (`LepacySQLiteDetector.cpp`, `delphi/compact/DELPHI.xml`):** Standard `DECLARE_DETELEMENT(LepacySQLiteDetector, ...)` plugin supporting `${ENV_VAR}` expansion in `db="..."` and all builder options.
  - **Standalone verification & benchmark driver (`common/dd4hep/tests/lepacy_dd4hep_check.cpp`):** Builds geometry, closes & voxelizes TGeo, validates `FindNode(0,0,0)` and `B(0,0,0)`, and reports deduplication ratios & timings.
- Validated end-to-end against local Spack `dd4hep@1.38` (`root@6.40.04`, `geant4@11.4.3`, `sqlite@3.54.1`, `nlohmann-json@3.12.0`):
  - **Full real DELPHI detector (`/tmp/delphi_va0u.sqlite`, `59,122` physical nodes, max depth 7):**
    - With deduplication: `6,505` → **`3,233` unique solids** (`50.3%` reduction), `6,757` → **`3,501` unique volumes** (`48.2%` reduction, `16.9×` average node reuse), `151` lazy materials created, `7,715` placement calls (`2,558` identity + `2,754` pure translation = `68.9%` fast-path), SQLite load **`14.0 ms`**, DD4hep build **`128.6 ms`**, TGeo close/voxelize **`7.4 ms`** (**~150 ms total**).
    - Without deduplication (`--no-dedup`): `6,504` unique solids, `6,581` unique volumes, identical `59,122` physical nodes.
    - `FindNode(0,0,0)` → `/world_volume_1/DELF_0/BEAS_0/BEAS__VPIC_0`, `B(0,0,0) = (0, 0, 1.23) T`.
  - **`geoPluginRun -input delphi/compact/DELPHI.xml -plugin DD4hep_DetectorCheck -name DELPHI -geometry -structure`:** **PASSED** (`1` structure element, `59,121` placements, `59,122` total elements, **0 errors**).
  - **`materialScan` (`0 -> 5500 mm` along $+x$):** cleanly traversed real DELPHI barrel layers `BEA → VD → ID → TPC → OD → HPC → COI → TOF → HAB → MUB` (`136.1 X0`, `10.4 λ_I`).
  - **DELPHI `VD,BEA` subset (`2,540` nodes):** `28` lazy materials, `273` unique solids (`81%` reduction), `557` unique volumes (`69%` reduction), built in `6.5 ms`.
  - **Mini DELPHI fixture (`/tmp/mini_delphi.sqlite`, all 13 shapes + `COMG` + `*REPL` + `1.23 T`):** built & closed in `2.9 ms`, `B(0,0,0) = 1.23 T`.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #5)
- **Single-PR input tokens:** 194,659 uncached (+ 11,655,067 cache read = 11,849,726 total input)
- **Single-PR output tokens:** 48,451

- **Source:** Summed across 42 `PLANNER_RESPONSE` steps (steps 617–744) in the Antigravity session `transcript.jsonl` from the PR #5 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `root@6.40.04`, `geant4@11.4.3`, `sqlite@3.54.1`, `nlohmann-json@3.12.0`, `cmake 4.4`:
  - `cmake -S common/dd4hep -B /tmp/lepacy_dd4hep_build && cmake --build /tmp/lepacy_dd4hep_build -j 8` (0 warnings, 0 errors)
  - `/tmp/lepacy_dd4hep_build/lepacy_dd4hep_check` on `/tmp/delphi_va0u.sqlite` (full dedup, `--no-dedup`, `--subsystems VD,BEA`) and `/tmp/mini_delphi.sqlite`
  - `geoPluginRun -input delphi/compact/DELPHI.xml -plugin DD4hep_DetectorCheck -name DELPHI -geometry -structure` (59,122 elements, 0 errors)
  - `materialScan delphi/compact/DELPHI.xml 0 0 0 5500 0 0`
- **Python:** `Python 3.14.6` — `common/tests` (`7/7` passed in `0.042s`) and `delphi/tests` (`8/8` passed in `0.038s`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
