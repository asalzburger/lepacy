# Task Artifact: PR #11 — aleph-tpc-ecal

- **PR:** #11
- **Branch:** `aleph-tpc-ecal`
- **Date:** 2026-12-21
- **Detector / Scope:** `aleph` (`aleph/tools/galeph2db/`, `aleph/tests/test_galeph2db.py`, `aleph/README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Ready, go on.

### Conversation Summary & Decisions
- Synced `main` (containing merged PR #10 `aleph-bos-aggean`) and branched `aleph-tpc-ecal` to implement **Phase 2** of `aleph/PLAN.md`.
- Extended `aleph/tools/galeph2db/geant3_builder.py` with:
  - `gsposp()` (GEANT3 `GSPOSP` parameterized placement with automatic deduplication of identical `(name, par)` variants so repeated shapes share one `logical_volume`),
  - `gsdvn()` / `gsdvn2()` ($\phi$-sector division of `TUBE`/`TUBS`/`PCON` into `ndiv` placed copies of a single shared sector `logical_volume`),
  - `find_medium()` (`AGMEDI`), and automatic sensitivity inheritance for `gsposp`-derived variants.
- Added `aleph/tools/galeph2db/tpc_coil_quad.py`:
  - `build_tpc()`: faithful port of `gal309/geom/agtpch.F` reading `TCGD` & `PMG1` (rows 81–93), constructing `TPCR`, `TPC`, sensitive active drift halves `TPHF`, inner/outer cages (`TPWI`/`TPWO`), central mylar membrane + supports (`TPIS`, `TPMI`, `TPMO`, `TPMB`×3), G10 reinforcing ring (`TPMG`), resistor chain (`TPRC`), laser prisms/mirrors (`TPR1..3`, `TM11..43`), and endplates (`TPEP`).
  - `build_coil()`: faithful port of `gal309/geom/agcoil.F` reading `COG1` (`COIL`, `COBY`, `COEN`, `COBI`, `COBO`, `COIN`, `COUT`, `COCO`, `COCI`, `COEO`, `COEI`, `COMI`/`COMO`×12, `COII`, `COIO`, `COEP`, `COBE`).
  - `build_quad()`: faithful port of `gal309/geom/agquad.F` reading `QUG1` (`QUEA`/`QUEB`, `QUAA`/`QUAB`, `QUVI`, `QUPU`, `QUVA`).
- Added `aleph/tools/galeph2db/ecal.py`:
  - `EcalVolumeSolver`: pure-Python port of `EVOLPL` + `EVOLCR` + `VECT4` + `ECTILT` reading ECAL planes and corner intersections directly from `EVOL`, `EVLF`, `ELNF`, `ECRP`, `ESCO`, and `ECGN` (`tilt = -0.0327 rad`).
  - `init_ecal_materials()`: exact port of `gal309/geom/agemat.F` barrel/endcap wire-layer, light/dense stack, passive average, resin bag, cable, and electronics-box mixtures.
  - `build_ecal()`: exact port of `gal309/geom/agecal.F` + `agecpm.F(1)` (12 barrel modules with sensitive `EBS1`–`3` and PVC separators `EBSP`; 2×12 endcap petals with sensitive `ECS0`–`3`/`EDS0`–`3`, Alu separators `ECSP`, resin bag `ECRB`, and passive TPC feet/cables/electronics boxes/petal supports).
- Updated `aleph/tools/galeph2db/converter.py` (`DEFAULT_SUBSYSTEMS = ("BP", "VD", "IT", "TP", "EC", "CO", "QU", "SI")`, exact `agchck.F` `AGLIMR`/`AGLIMZ` using `TCGD`, `EcalVolumeSolver`, `COG1`, and `QUG1`), `aleph/tests/test_galeph2db.py`, and `aleph/README.md`.
- Verified end-to-end on real `/cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf` and in C++ `lepacy_dd4hep_check` (zero C++ changes!):
  - **LEP2 (`200000`):** `103` materials, `107` tracking media, `328` logical volumes, `771` placements, **15** sensitive templates (`VWSS`, `ITC`, `TPHF`, `EBS1`–`3`, `ECS0`–`3`, `EDS0`–`3`, `SSIL`), `lepacy_db validate: OK` → **5,742 physical nodes** loaded in **3.47 ms** (`Origin: /world_volume_1/ALEF_1/BTUB_0/BVAC_0`, `B(0,0,0) = (0, 0, 1.5) T`, 0 disjoint-mother warnings).
  - **LEP1 (`199400`):** `108` materials, `108` tracking media, `314` logical volumes, `543` placements, **15** sensitive templates (`VDWS`, `ITC`, `TPHF`, `EBS1`–`3`, `ECS0`–`3`, `EDS0`–`3`, `SSIL`), `lepacy_db validate: OK` → **4,268 physical nodes** loaded in **2.52 ms** (`B(0,0,0) = (0, 0, 1.5) T`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #11)
- **Single-PR input tokens:** 112,954 uncached (+ 4,595,040 cache read = 4,707,994 total input)
- **Single-PR output tokens:** 47,714

- **Source:** Summed across 13 `PLANNER_RESPONSE` steps (steps 1247–1293) in the Antigravity session `transcript.jsonl` from the PR #11 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`, system Python `3`, and Spack Python `3.14.10`
- **CVMFS mount:** `/cvmfs/aleph.cern.ch` (`i386_redhat42/dbase/adbs314.daf`, `reference/cvs/gal309/geom/{agtpch,agecal,agecpm,agemat,agcoil,agquad}.F`, `reference/cvs/aleph316/{edes,tdes}/*.F`)
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `sqlite@3.54.1`:
  - `python3 -m galeph2db convert adbs314.daf --period 200000 --validate` & `--period 199400 --validate`
  - `/tmp/lepacy_root_build/bin/lepacy_dd4hep_check --experiment aleph --expect-bz 1.5` (both `aleph_200000` and `aleph_199400` passed)
  - `python3 -m unittest discover` (`common`: 7/7, `delphi`: 8/8, `aleph`: 4/4)
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`4/4` passed in `1.34 s`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
