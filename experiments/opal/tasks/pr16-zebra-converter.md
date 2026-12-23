# Task Artifact: PR #16 — opal-zebra-converter

- **PR:** #16
- **Branch:** `opal-zebra-converter`
- **Date:** 2026-12-21
- **Detector / Scope:** `opal` (`opal/tools/gopal2db/`, `opal/tests/test_gopal2db.py`, `opal/README.md`, `opal/tasks/pr16-zebra-converter.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> You are good to go, shoot at it !

### Conversation Summary & Decisions
- Synced `main` (`c2e6dff`, containing merged PR #14 & PR #15) and branched `opal-zebra-converter` to execute **Phase 1** of `opal/PLAN.md`.
- Implemented the pure-Python zero-dependency package `opal/tools/gopal2db/`:
  - `zebra_fz.py`: CERNLIB ZEBRA FZ reader auto-detecting and decoding both **Exchange mode (`.fxinit`)** (`LREC = 8100` words, steering + fast continuation blocks) and **Native mode (`.fzinit`)** (big-endian Fortran unformatted sequential records with `type=2/3` pilots, `type=4` overflow relocation tables, `type=7/8` bank continuations) with exact relocation-table pointer resolution.
  - `geant3_zebra.py`: Full GEANT3 `INIT` bank decoder for `JMATE` (elements + `JMIXT`/`MAMI` mixtures), `JTMED`, `JROTM` (transposing Fortran column-major 3×3 matrices into row-major active local-to-parent transforms while preserving reflections `det = -1`), `JVOLUM` (all 11 shapes including `TRAP` from GEANT3 internal tangents, `PARA → trap`, twisted `GTRA → arb8`, `PCON`/`PGON` duplicate/zero-thickness cap sanitization for ROOT `TGeoPcon`, `GSPOSP` overrides, and `GSDVN`/`GSDVT` `phi`/`z`/`y`/`x` division expansion), and `JSET` (`17` sensitive detector sets).
  - `converter.py`, `cli.py`, `__main__.py`: maps OPAL volumes cleanly to all 17 active subdetectors (`SI, CV, CJ, CZ, TB, TE, PB, PE, EB, EE, HB, HE, HP, MB, ME, FD, SW`, with `FKLS` passive per `GOPAG143`) + passive support (`BP, CO, OPAL`), keeps multi-subdetector air envelopes (`OPAL, BRL-, C, CTP-, ECA-, FDL-, FDR-`) under `OPAL` for Phase 2 unwrapping, adds the `0.435 T` warm solenoid (`r_max = 2037.5 mm`, `|z| <= 3067.5 mm`), and provides `python3 -m gopal2db inspect|convert`.
- Added self-contained unit tests (`opal/tests/test_gopal2db.py`) synthesizing valid Exchange `.fxinit` and Native `.fzinit` binaries in memory (covering mixtures, `GSPOSP`, `GSDVN` phi divisions, reflections, `TRAP`/`PARA`/`GTRA`, and `JSET`) with zero CVMFS dependency.
- Verified **100% of OPAL** on real `/cvmfs/opal.cern.ch/db/` dumps and in C++ `lepacy_dd4hep_check` (zero C++ changes!):
  - **LEP2 final (`fullg142.fxinit`, Exchange mode):** `71` materials, `86` tracking media, `678` logical volumes (**117** sensitive templates across all 17 active subdetectors), `4,408` placements, `lepacy_db validate: OK (0 warnings)` → **`84,784` TGeo nodes / `577` volume UIDs** built in **`14.17 ms`** (`Origin: /world_volume_1/OPAL_1/BRLM_0/BTU1_0/BEAW_0`, `B(0,0,0) = (0, 0, 0.435) T`, `ECA-` auto-promoted to Assembly).
  - **LEP1 (`fullg134.fzinit`, Native mode):** `68` materials, `78` tracking media, `662` logical volumes (**119** sensitive templates), `3,770` placements, `lepacy_db validate: OK (0 warnings)` → **`83,323` TGeo nodes / `583` volume UIDs** built in **`12.53 ms`** (`B(0,0,0) = (0, 0, 0.435) T`).
- Reconfigured CMake & ran full CTest suite: **6/6 tests passed** in `2.36 s` (including newly auto-discovered `lepacy_python_opal`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #16)
- **Single-PR input tokens:** 100,406 uncached (+ 5,649,924 cache read = 5,750,330 total input)
- **Single-PR output tokens:** 58,009

- **Source:** Summed across 21 `PLANNER_RESPONSE` steps (steps 1578–1634) in the Antigravity session `transcript.jsonl` from the PR #16 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with Spack `ci-dependencies` (`dd4hep@1.38`, `geant4@11.4.3`, `root@6.40.04`, `sqlite@3.54.1`, `cmake@4.4`, Python `3.14.10`):
  - `python3 -m unittest discover -s opal/tests -v` (`2/2` passed in `0.033 s`)
  - `python3 -m gopal2db convert /cvmfs/opal.cern.ch/db/fullg142.fxinit -o /tmp/opal_fullg142.sqlite --validate`
  - `python3 -m gopal2db convert /cvmfs/opal.cern.ch/db/fullg134.fzinit -o /tmp/opal_fullg134.sqlite --validate`
  - `/tmp/lepacy_root_build/bin/lepacy_dd4hep_check --experiment opal --expect-bz 0.435` (both `opal_fullg142` and `opal_fullg134` passed)
  - `ctest --test-dir /tmp/lepacy_root_build --output-on-failure` (`6/6` passed in `2.36 s`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
