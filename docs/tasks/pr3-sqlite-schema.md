# Task Artifact: PR #3 — sqlite-schema

- **PR:** #3
- **Branch:** `lepacy-sqlite-schema`
- **Date:** 2026-12-18
- **Detector / Scope:** `lepacy` (`common/` — shared across ALEPH, DELPHI, L3, OPAL)

## Task (Prompt & Conversation)

### Design & Cross-Experiment Survey Prompts
> Let us start with Stage A of the delphi plan - the parser. Also, let us discuss what output format the parser could generate in order to create a modern Database from which we can build the DD4hep sources (or is such a step redundant - if so, argue for it)

> Ok, let's first see if we can come to a common sqlite format for aleph/delphi/opal ... that could creacte common translation modules for them

> I have mounted /cvmfs/aleph.cern.ch have a look if you can find the alpeh detector description there

> opal.cern.ch is mounted, go and look for the detector description there

> I still try to find a l3 detector description ... do you have any trail to follow ?

### Implementation Request
> Let's start with PR3 then, I will start tracing the sil3 geometry in parallel

### Follow-up Request (CI)
> Please also add the pytest as CI to the repository

### Conversation Summary & Decisions
- Evaluated whether an intermediate modern database is redundant and concluded a canonical SQLite schema is the cleanest decoupling boundary: it isolates 1990s format quirks (CARGO `.asc`, GEANT3 `INIT` FZ, ADBSCONS BOS) from modern C++ DD4hep plugins, preserves multi-year IOV/run-range versioning, and enables a single shared DD4hep builder across all LEP detectors.
- Inspected `/cvmfs/aleph.cern.ch` (GALEPH 3.09 `ageome.F`/`aggean.F`, `adbs314.daf`/`epio`, `bankal.fmt`, `sbank.lbf`) and `/cvmfs/opal.cern.ch` (GOPAL 1.44 `gopag144.car`/`opgeom.f`, 18 serialized GEANT3 ZEBRA FZ `INIT` files `db/fullg124.fzinit`–`fullg142.fxinit`, `opalcal.rzexp1`–`13`), confirming that ALEPH, OPAL, and L3 (`SIL3`) share a GEANT3 model alongside DELPHI's CARGO/DDAPP model.
- Incorporated three cross-experiment requirements into `common/schema/lepacy_db.sql` (`v0.1.0`):
  1. Optional `tracking_media` table for GEANT3 media/step-limit/cut parameters (`GSTMED`/`GSTPAR`).
  2. Unified `material_components` supporting `atom`, `mass`, and `volume` fractions (covering both DELPHI `CONS`/`FRAC` and ALEPH/GEANT3 `ELEM`/`COMP`/`MATE`).
  3. Flexible `epochs` supporting both timestamp IOVs (DELPHI) and run ranges + `setup_codes_json` (ALEPH `ADBR`, OPAL `expt`).
- Implemented the zero-dependency Python package `common/python/lepacy_db/` (`models.py` with `Transform3D.from_euler_zxz` and `Transform3D.from_geant3_angles`, `shapes.py` validating all 16 canonical shapes, `database.py`, `validate.py`, and `cli.py`) plus 7 stdlib `unittest` tests in `common/tests/test_lepacy_db.py` (all passing in `0.041s`).
- Added GitHub Actions workflow `.github/workflows/python-tests.yml` running `pytest` across Python `3.11` and `3.13`, installing `common/` editably, smoke-checking the `lepacy-db` CLI entry point, and automatically picking up `<detector>/tests` directories as detector parsers are added.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #3)
- **Single-PR input tokens:** 213,354 uncached (+ 11,179,515 cache read = 11,392,869 total input)
- **Single-PR output tokens:** 50,467

### Breakdown
| Stage | Steps | Uncached Input | Cache Read | Total Input | Output |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Initial PR #3 (`common/` schema, package, tests, push & open) | 22 | 205,590 | 9,766,855 | 9,972,445 | 48,785 |
| Follow-up CI workflow (`.github/workflows/python-tests.yml`) | 3 | 7,764 | 1,412,660 | 1,420,424 | 1,682 |
| **PR #3 Total (up to CI commit)** | **25** | **213,354** | **11,179,515** | **11,392,869** | **50,467** |
| *Prior cross-LEP design + ALEPH/OPAL/L3 CVMFS survey* | *37* | *153,559* | *13,128,332* | *13,281,891* | *25,227* |

- **Source:** Summed from `PLANNER_RESPONSE` entries in the Antigravity session `transcript.jsonl` right before committing PR #3 (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Python:** `Python 3.14.6` (with stdlib `sqlite3` `3.53.4`) — ran `PYTHONPATH=common/python python3 -m unittest discover -s common/tests -v` (7/7 tests passed in `0.041s`) and `transcript.jsonl` token summary
- **CVMFS mounts inspected during schema design:** `/cvmfs/delphi.cern.ch`, `/cvmfs/aleph.cern.ch`, `/cvmfs/opal.cern.ch`
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch sync, commits, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
