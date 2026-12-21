# Task Artifact: PR #10 — aleph-bos-aggean

- **PR:** #10
- **Branch:** `aleph-bos-aggean`
- **Date:** 2026-12-21
- **Detector / Scope:** `aleph` (`aleph/tools/galeph2db/`, `aleph/tests/test_galeph2db.py`, `aleph/README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Go on, the plan is merged.

### Conversation Summary & Decisions
- Synced `main` (containing merged PR #7 and PR #9 `aleph-planning`) and branched `aleph-bos-aggean` to implement **Phase 1** of `aleph/PLAN.md`.
- Implemented the zero-dependency pure-Python `galeph2db` package under `aleph/tools/galeph2db/`:
  - `bos_daf.py`: Pure-Python reader for native little-endian IEEE 32-bit ALEPH BOS Direct-Access Files (`adbs314.daf`), indexing all 2,884 `(NAME, NR)` banks across 484 unique bank names, decoding multi-record banks, resolving `ADBR(0)` epochs (`--period` / `--run`), and performing exact `ALGTDB` nearest-`<=` lookups. Also provides an in-memory `BosBankStore` for synthetic unit tests.
  - `geant3_builder.py`: Virtual GEANT3 geometry/material recorder implementing `GMATE` (materials 1–16 with exact GEANT3 spellings), `GSMATE`, `GSMIXT` (`atom`/`mass` and recursive `MATE`/`COMP` material mixtures via `component_type='material'`), `AGMIX` thickness-weighted density/fraction averaging, `GSTMED`, `GSROTM` (`Transform3D.from_geant3_angles`), `GSVOLU`, `GSPOS`, and `IAGSEN` sensitivity tagging — lowering all 7 ALEPH GEANT3 shapes (`TUBE`, `TUBS`, `PCON`, `BOX`, `TRD1`, `TRAP`, `PARA`) directly into `common/python/lepacy_db`.
  - `aggean.py`: Faithful Python port of `gal309/geom/aggean.F` plus exact ports of VDET face placement (`agvf96.F` for LEP2 VDET-II and `agvf92.F` for LEP1 VDET-I using `VDLA`/`VSLT`/`VZPW`/`VVOL`/`VPOS` per `aleph316/vdes/`) and SCAL 12-layer crystal/ceramic placement (`agsi92.F` using `SIGO`).
  - `converter.py` & `cli.py`: Initializes `ageome.F` base materials (1–27), `agemat.F` base alloys, `agchck.F` envelope limits (`ALEF`, `CDET`, `PASV`/`PASW`, `ECEA`/`ECEB`), builds all four Tier-1 `AGGEAN` subdetectors (`BP`, `VD`, `IT`, `SI`), attaches the ALEPH `1.5 T` superconducting solenoid field (`ALFIEL = 15.0 kG`, `r_max = 2647 mm`), and exports validated canonical LEPacy SQLite DBs (`list-epochs` and `convert` subcommands).
- Verified end-to-end on real `/cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf` and loaded straight into the existing C++ `lepacy_dd4hep_check` binary (zero C++ changes!):
  - **LEP2 (`200000`, VDET-II):** `68` materials, `58` tracking media, `148` logical volumes, `507` placements (`24` VDET-II faces, `12` SCAL layers, `3` sensitive templates `VWSS`/`ITC`/`SSIL`), `lepacy_db validate: OK` → DD4hep loaded `4,859` physical nodes in `2.8 ms` (`Origin node: /world_volume_1/ALEF_1/BTUB_0/BVAC_0`, `B(0,0,0) = (0, 0, 1.5) T`, 0 disjoint-mother warnings).
  - **LEP1 (`199400`, VDET-I):** `73` materials, `59` tracking media, `134` logical volumes, `279` placements (`24` VDET-I faces, `12` SCAL layers, `3` sensitive templates `VDWS`/`ITC`/`SSIL`), `lepacy_db validate: OK` → DD4hep loaded `3,385` physical nodes in `1.6 ms` (`B(0,0,0) = (0, 0, 1.5) T`).
- Added self-contained unit tests in `aleph/tests/test_galeph2db.py` (no CVMFS required; auto-discovered by both GitHub Actions `pytest` CI and CMake/CTest `lepacy_python_aleph`) and updated `aleph/README.md`.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #10)
- **Single-PR input tokens:** 148,451 uncached (+ 6,885,769 cache read = 7,034,220 total input)
- **Single-PR output tokens:** 56,445

- **Source:** Summed across 28 `PLANNER_RESPONSE` steps (steps 1150–1230) in the Antigravity session `transcript.jsonl` from the PR #10 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`, system Python `3`, and Spack Python `3.14.10`
- **CVMFS mount:** `/cvmfs/aleph.cern.ch` (`i386_redhat42/dbase/adbs314.daf`, `reference/cvs/gal309/geom/*.F`, `reference/cvs/aleph316/{vdes,sdes}/*.F`)
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `sqlite@3.54.1`:
  - `python3 -m galeph2db convert adbs314.daf --period 200000 --validate` & `--period 199400 --validate`
  - `/tmp/lepacy_root_build/bin/lepacy_dd4hep_check --experiment aleph --expect-bz 1.5` (both `aleph_200000` and `aleph_199400` passed)
  - `python3 -m unittest discover` (`common`: 7/7, `delphi`: 8/8, `aleph`: 3/3)
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`4/4` passed in `1.49 s`, including auto-discovered `lepacy_python_aleph`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
