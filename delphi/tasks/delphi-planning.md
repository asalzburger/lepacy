# Task Artifact: delphi-planning

- **PR / Branch:** `delphi-planning`
- **Date:** 2026-12-18
- **Detector / Scope:** `delphi`

## Task (Prompt & Conversation)

> I have mounted /cvmfs/delphi.cern.ch which should be readable, can you find a starting point for the DELPHI detector description ?

> There is already a delphi directory, this is where we start. Here are a few rules, which should be encoded and used for this project (if needed make memory files for furhter treatment).
>
> - detectors live in their own directories in the checked out lepacy repository
> - new tasks are new pull requests, the branches should be called <detector>-task
> - every task/PR should record in a small artifact:
>   - task (i.e. user prompt und conversion)
>   - model used
>   - input + output token used
>   - locally run software
>
> Make a initial PR that makes these rules explicit.
>
> Make a first task PR summarising the planning for the DELPHI -> DD4hep steps, it will then be signed off and

### Conversation Summary & Decisions
- Inspected the local macOS ARM64 Spack environment (`/Users/salzburg/Documents/work/externals/ci-dependencies`) and confirmed `dd4hep@1.38`, `edm4hep@1.2`, `podio@1.9`, `root@6.40.04` (`~opengl`), `geant4@11.4.3` (`~data`), and `actsvg@0.4.57` are installed natively.
- Explored `/cvmfs/delphi.cern.ch` and located the authoritative DELPHI Detector Database resources:
  - Binary database (`condition-data/DBgeom.dat`, `DBsysf.dat`, `DBcalb.dat`) and prebuilt macOS ARM64 CARGO tools (`dtobcd`, `dlist`, `dplot`) under `releases/darwin-15-arm64/latest/bin/`.
  - Frozen plain-text CARGO ASCII snapshots under `simana/<release>/dat/` (e.g., `cernsnap98a_nomlep.asc`, `cernsnap99_nomlep.asc`, `cernsnap2001_vd2000.asc`), the self-documenting schema (`export_v.sysf500`), DDAPP/CARGO PDF manuals (`ddapp600.pdf`, `cargo600.pdf`), and the Fortran implementation (`ddapp600.car`).
- Ran an automated Python inventory script over `cernsnap98a_nomlep.asc` (229 materials, 8,672 `DETG` records, 128 `SDVG` records, 50 top-level modules, max depth 6, 1,915 `*REPL` replications, 108 `*COMG` booleans, and exact counts across all 13 `SHAP` primitives + `DUMY`).
- Authored [`delphi/PLAN.md`](../PLAN.md) and [`delphi/README.md`](../README.md) proposing a two-stage CARGO-to-IR + DD4hep C++ plugin architecture split into 8 concrete, reviewable PR phases, with explicit sign-off questions before implementation begins.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used
- **Delta since `lepacy-rules` commit (5 planner steps for `delphi-planning`):**
  - Input tokens: 17,610 uncached + 1,248,062 cache read = 1,265,672 total input
  - Output tokens: 8,805
- **Combined rules + planning turn (15 planner steps up to commit):**
  - Input tokens: 50,661 uncached + 3,630,221 cache read = 3,680,882 total input
  - Output tokens: 20,425
- **Cumulative session (51 planner steps up to commit, including CVMFS/PDF exploration):**
  - Input tokens: 348,232 uncached + 6,828,359 cache read = 7,176,591 total input
  - Output tokens: 38,894
- **Source:** Summed from `PLANNER_RESPONSE` entries in the Antigravity session `transcript.jsonl` right before committing this PR (excludes the final commit/PR-creation step).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Python:** `Python 3.14.6` — ran custom CARGO ASCII snapshot inventory script on `cernsnap98a_nomlep.asc` and transcript token summary
- **CVMFS mount:** `/cvmfs/delphi.cern.ch` — read `README.md`, `RELEASE-HISTORY.md`, `setup.sh`, `docs/ddb/ddapp600.pdf`, `docs/ddb/cargo600.pdf`, `releases/darwin-15-arm64/v16082025/ddb/README.md`, `simana/va0u/dat/export_v.sysf500`, and `simana/va0u/dat/cernsnap98a_nomlep.asc`
- **Local Spack environment:** `/Users/salzburg/Documents/work/externals/spack` + `/Users/salzburg/Documents/work/externals/ci-dependencies` (`spack find -v` confirming `dd4hep@1.38`, `edm4hep@1.2`, `podio@1.9`, `root@6.40.04`, `geant4@11.4.3`, `actsvg@0.4.57`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commits, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
