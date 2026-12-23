# Task Artifact: PR #12 — aleph-hcal-muons-lcal

- **PR:** #12
- **Branch:** `aleph-hcal-muons-lcal`
- **Date:** 2026-12-21
- **Detector / Scope:** `aleph` (`aleph/tools/galeph2db/`, `aleph/tests/test_galeph2db.py`, `aleph/README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Launch Phase-3 .. here we go!

### Conversation Summary & Decisions
- Synced `main` (containing merged PR #11 `aleph-tpc-ecal`) and branched `aleph-hcal-muons-lcal` to implement **Phase 3** of `aleph/PLAN.md`, completing 100% of the ALEPH detector geometry.
- Implemented three new parametric GALEPH geometry builders reading directly from ADBSCONS BOS banks in `adbs314.daf`:
  - `aleph/tools/galeph2db/hcal.py` (`aghcal.F` + `agecpm.F(2)`): reads `HCAL`, `HBGE`, `HEGE`, `HEND`, `HBDE`, `HCOS`, and `PMG1`; builds HCAL barrel (`HCBL` → `HBAL` → 12 `HBAR` sectors → 24 `HBMO`/`HBME` iron/streamer-tube modules, `HBN1`/`HBN2` cable notches, 23 sensitive `HBLA`/`HBL1`/`HBL2` layers), HCAL endcaps (`HCEA`/`HCEB` → `HCPA`/`HCPB` → 6 `HCMA`/`HCMB` sextants → `HCMO`/`HCME` + 22 sensitive `HCLA` layers), and passive `EPBX` electronics/cables above the inner endcaps.
  - `aleph/tools/galeph2db/muon.py` (`agmuch.F`): reads `MBAG`/`MBSG`/`MBTG`, `MMAG`/`MMSG`/`MMTG`, `MECG`/`MESG`/`METG`; builds `MUON` envelope, inner barrel `MUB1` inside `HBAR`, 12 outer barrel `MUB2` modules in `MUBO`, middle-angle `MUM1`/`MUM2` modules (`MMIA`/`MMBA`/`MMOA`/`MMIB`/`MMBB`/`MMOB`), and endcap `MUC1`/`MUC2` modules (`MCIA`/`MCOA`/`MCIB`/`MCOB`), marking all 6 chamber families sensitive (`tracker`).
  - `aleph/tools/galeph2db/lcal.py` (`aglcal.F`): reads `LCAL`, `LMTY`, `LSCO`, `LALI`; builds `LCEA`/`LCEB`, 4 aligned half-cylindrical `LCMO` modules, optional LEP2 inner Pb ring `LCSH` (`period >= 199510`) and post-crack Pb/W absorber `LSCP` + sensitive NE110 scintillator `LSCI` (`period >= 199700`), INOX screw front plate (`LSBR`/`LSFR`/`LSCR`), `LCIN`/`LCBP`/`LCSI`/`LCSO`, sensitive stacks `LC12` & `LCS3` (with `LCSW`/`LCSG`/`LCDL`/`LEAD` cutouts), and rear plate `LCCA`.
- Updated `aleph/tools/galeph2db/converter.py` (`DEFAULT_SUBSYSTEMS = ("BP", "VD", "IT", "TP", "EC", "LC", "SI", "CO", "QU", "HC", "MU")`, full `agchck.F` envelope limits across all 11 subsystems), added synthetic HCAL/LCAL tests to `aleph/tests/test_galeph2db.py`, and updated `aleph/README.md`.
- Verified **100% of ALEPH** on real `/cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf` and in C++ `lepacy_dd4hep_check` (zero C++ changes!):
  - **LEP2 (`200000`):** `124` materials, `131` tracking media, `497` logical volumes (**109** sensitive templates across all 8 active subdetectors `VD`, `IT`, `TP`, `EC`, `LC`, `SI`, `HC`, `MU`), `1,069` placements, `lepacy_db validate: OK` → **8,272 physical nodes** / `468` volume UIDs loaded in **4.19 ms** (`Origin: /world_volume_1/ALEF_1/BTUB_0/BVAC_0`, `B(0,0,0) = (0, 0, 1.5) T`, 0 disjoint-mother warnings).
  - **LEP1 (`199400`):** `127` materials, `129` tracking media, `480` logical volumes (**108** sensitive templates), `829` placements, `lepacy_db validate: OK` → **6,786 physical nodes** / `450` volume UIDs loaded in **3.42 ms** (`B(0,0,0) = (0, 0, 1.5) T`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #12)
- **Single-PR input tokens:** 97,191 uncached (+ 5,975,282 cache read = 6,072,473 total input)
- **Single-PR output tokens:** 36,710

- **Source:** Summed across 13 `PLANNER_RESPONSE` steps (steps 1312–1360) in the Antigravity session `transcript.jsonl` from the PR #12 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`, system Python `3`, and Spack Python `3.14.10`
- **CVMFS mount:** `/cvmfs/aleph.cern.ch` (`i386_redhat42/dbase/adbs314.daf`, `reference/cvs/gal309/geom/{aghcal,agmuch,aglcal,agchck}.F`, `reference/cvs/aleph316/hdes/*.F`)
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `sqlite@3.54.1`:
  - `python3 -m galeph2db convert adbs314.daf --period 200000 --validate` & `--period 199400 --validate`
  - `/tmp/lepacy_root_build/bin/lepacy_dd4hep_check --experiment aleph --expect-bz 1.5` (both full `aleph_200000` and `aleph_199400` passed)
  - `python3 -m unittest discover` (`common`: 7/7, `delphi`: 8/8, `aleph`: 5/5)
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`4/4` passed in `1.56 s`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
