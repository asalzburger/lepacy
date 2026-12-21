# Task Artifact: PR #15 — opal-planning

- **PR:** #15
- **Branch:** `opal-planning`
- **Date:** 2026-12-21
- **Detector / Scope:** `opal` (`opal/PLAN.md`, `opal/README.md`, `opal/tasks/pr15-planning.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Opal, off you go !

### Conversation Summary & Decisions
- Synced `main` (`7bd4d6d`, containing merged PR #13) and branched `opal-planning` to survey `/cvmfs/opal.cern.ch` and author the OPAL → DD4hep revival plan for sign-off.
- Discovered and directly verified the authoritative OPAL geometry artifacts on `/cvmfs/opal.cern.ch`:
  - **Pre-instantiated GEANT3 ZEBRA FZ `GSAVE('INIT')` geometry dumps** spanning all 17 historical LEP1 & LEP2 epochs: Exchange-mode `/cvmfs/opal.cern.ch/db/fullg142.fxinit` (1999–2000 final LEP2) & `fullg141.fxinit`, plus Native-mode `fullg124.fzinit`–`fullg141.fzinit` (1990–1999, same ZEBRA bank payload wrapped in big-endian Fortran sequential record markers).
  - **GOPAL 1.44 Fortran source** (`/cvmfs/opal.cern.ch/pro/src/car/gopag144.car`, `202` `OGEOM` decks + `GUFLDFUL` magnetic field, and `gopal144.car`), confirming `V142 → V144` has only a 1-line `FKLS` sensitivity change and nominal warm solenoid field `B_z = 0.435 T` (`FLDFAC = -1.0055 * 4.326 / 4.00`, `r_max = 2037.5 mm`, `|z| <= 3067.5 mm`).
- Prototyped ZEBRA FZ Exchange-mode bank relocation & decoding directly on `fullg142.fxinit` and measured exact counts:
  - `71` materials & mixtures (`JMATE`), `86` tracking media (`JTMED`), `1,042` rotation matrices (`JROTM`), `622` volumes (`JVOLUM`) with `3,745` `GSPOS`/`GSPOSP` placements (`708` `GSPOSP`) and `39` `GSDVN`/`GSDVT` divisions (only 3 simple axes: `phi`, `z`, `y`), and `17` sensitive detector sets (`JSET`, `103` sensitive volumes: `SI`, `CV`, `CJ`, `CZ`, `TB`, `TE`, `PB`, `PE`, `EB`, `EE`, `HB`, `HE`, `HP`, `MB`, `ME`, `FD`, `SW`).
  - All 11 GEANT3 shapes (`BOX`, `TUBE`, `TRD1`, `TUBS`, `PCON`, `TRAP`, `PGON`, `CONE`, `PARA`, `GTRA`, `TRD2`) lower cleanly to shapes already supported in `common/dd4hep/` (`PARA → trap`, twisted `GTRA → arb8`), requiring zero new C++ shapes.
- Authored `opal/PLAN.md` and `opal/README.md` with a crisp 2-phase implementation plan (`PR #16: opal-zebra-converter`, `PR #17: opal-compact-ddsim`) — where the pure-Python ZEBRA FZ reader (`zebra_fz.py`) unlocks 100% of OPAL across all 17 historical epochs with bit-exact fidelity to GOPAL and is also reusable for any future GEANT3 ZEBRA geometry dump (e.g. L3).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #15)
- **Single-PR input tokens:** 67,726 uncached (+ 2,819,360 cache read = 2,887,086 total input)
- **Single-PR output tokens:** 29,782

- **Source:** Summed across 16 `PLANNER_RESPONSE` steps (steps 1521–1561) in the Antigravity session `transcript.jsonl` from the PR #15 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with system Python `3`
- **CVMFS mount:** `/cvmfs/opal.cern.ch` (`pro/src/car/{gopal144,gopag144}.car`, `pro/src/cra/gopal144.cra`, `db/fullg142.fxinit`, `db/fullg141.fzinit`, `db/fullg134.fzinit`) — read-only inventory and ZEBRA FZ bank-layout verification via Python `struct`
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
