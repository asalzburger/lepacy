# Task Artifact: PR #4 — cargo-parser

- **PR:** #4
- **Branch:** `delphi-cargo-parser`
- **Date:** 2026-12-18
- **Detector / Scope:** `delphi` (`delphi/tools/cargo2db/`, `delphi/tests/`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Let's do it, let us start with the delphi-cargo-parser

### Conversation Summary & Decisions
- Verified all DELPHI geometry math and database conventions directly against the authoritative Fortran source `/cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/ddb/src/car/ddapp600.car`:
  - **`REFR` & `MTRX` transforms** (`DSDETG`, `DXMATR`, `DL4MTX`, `DL4MUL`, `DL4UPP`, `DTRANS`): verified that `MTRX` stores translation (cm) + row-major 3×3 rotation, and `DXMATR` + `DL4MTX(MODE=1)` produces active local-to-parent rotation $R = \text{MX33}^T = R_z(-\psi) R_x(-\theta) R_z(-\phi)$. Cross-checked against real DELPHI VDX ladder `/VD**/HSL*/CLLA/MD13/HMDA/PLP1` (`MTRX` + `USER` survey endpoints) and `/VD**/HSL*/CLLA/MD13/MSUP` (`REFR`, $\phi=172.5^\circ$), agreeing to $< 10^{-3}\text{ mm}$. Added Gram-Schmidt polar cleanup for tiny 7-digit `REAL*4` drift (`0.9999999`).
  - **All 13 DELPHI `SHAP` primitives + `DUMY`** (`DLBRIK`, `DLCYL2`, `DLCYL3`, `DLFORB`, `DLPLNM`, `DLPOL6`, `DLSPHE`, `DL4MTA`, `D00PAR`, `D00SPH`): lowered strictly to canonical `lepacy_db` solids in `mm`/`rad` while preserving the exact DELPHI local origin `(0, 0, 0)` (off-center `CYL1`/`CYL3` lower to 2-plane `polycone`, `CYL2` to exact multi-plane `polycone`, `POL4` to `polyhedra`, `FORB`/`PL03`/`PL04`/`PL34`/`PL44`/`POL6`/off-center `SPHE`/`PARA` to outward-oriented watertight `tessellated` meshes, and `DUMY` to shared `assembly`).
  - **`COMG` boolean algebra** (`DSYNTA`): implemented recursive-descent parser with exact precedence (`:` > `*` > `+`/`-`), supporting expressions that omit `0`/`SHAP` and parenthesized `:ref` transforms like `(1+2):1 + (1+2):2`, with exact placement/child `frame_offset` compensation when the root left operand carries a non-identity transform.
  - **`*REPL` template sharing** (`DSREPL`, `DSDETG`): implemented short sibling, long path, legacy same-detector DFS, and chained replication, sharing `logical_volumes` templates directly when material matches and no own children are added, and cloning child placements when a replicant overrides material.
  - **CARGO format & updates:** implemented streaming `.asc` parser handling `*MATC`, `*GEOM` (`DETG` and `.SDVG$` sensing devices), clean `*CALB` skipping, multi-line compact `*FIELD` continuations, Fortran `*DBF` blocks, Y2K date normalization (`100MMDD`/`101MMDD` → `2000`/`2001`), `.B`/`.C`/`.F`/`.W`/`.Z` update overlays with `--vp` filtering, and `DSTARS` trailing-`*` padding for short 4-character material names (e.g. `FE  ` → `FE**`).
- Validated end-to-end on the full real DELPHI CVMFS snapshots (`cernsnap98a_nomlep.asc` + `cernsnap99_nomlep.asc` → `/tmp/delphi_va0u.sqlite`, not committed to git):
  - `229` materials (`0` missing), `6,505` solids, `189` boolean ops, `6,757` logical volumes, `8,672` placements (`1,915` shared `*REPL`, `0` unresolved, `0` synthesized parents), `128` sensing devices (`SDVG`), `1` nominal `DELPHI_solenoid` (`1.23 T`), `4,889` `*CALB` skipped.
  - Passed `lepacy-db validate` with **0 errors / 0 warnings**; all `2,088` tessellated solids verified 100% watertight with strictly positive volume; all `8,672` placement transforms verified right-handed (`det = +1`) with max orthogonality error `7.77e-16`.
- Added self-contained CARGO fixtures (`delphi/tests/fixtures/mini_delphi.asc`, `mini_delphi_update.asc`) and 8 stdlib `unittest` tests (`delphi/tests/test_cargo2db.py`) compatible with both local `unittest` and GitHub Actions `pytest` CI.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #4)
- **Single-PR input tokens:** 240,635 uncached (+ 7,313,909 cache read = 7,554,544 total input)
- **Single-PR output tokens:** 83,642

- **Source:** Summed across 44 `PLANNER_RESPONSE` steps (steps 459–592) in the Antigravity session `transcript.jsonl` from the PR #4 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Python:** `Python 3.14.6` (with stdlib `sqlite3` `3.53.4`):
  - `PYTHONPATH=common/python:delphi/tools python3 -m cargo2db convert /cvmfs/delphi.cern.ch/.../cernsnap98a_nomlep.asc /cvmfs/delphi.cern.ch/.../cernsnap99_nomlep.asc -o /tmp/delphi_va0u.sqlite --tag va0u_99 --validate` (`validation: OK`, 0 errors)
  - `PYTHONPATH=common/python python3 -m lepacy_db summary /tmp/delphi_va0u.sqlite` + mesh watertightness & transform orthogonality audit
  - `PYTHONPATH=common/python python3 -m unittest discover -s common/tests -v` (7/7 passed in `0.039s`)
  - `python3 -m unittest discover -s delphi/tests -v` (8/8 passed in `0.031s`, no `PYTHONPATH` required)
- **CVMFS mount inspected:** `/cvmfs/delphi.cern.ch` (`ddapp600.car`, `cernsnap98a_nomlep.asc`, `cernsnap99_nomlep.asc`, `cernsnap2001_fcb2000.asc`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
