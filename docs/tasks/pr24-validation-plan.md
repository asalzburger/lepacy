# Task Artifact: PR #24 — validation-plan

- **PR:** #24
- **Branch:** `validation-plan`
- **Date:** 2026-12-21
- **Detector / Scope:** repo-wide (`validation/PLAN.md`, `validation/README.md`, `docs/tasks/pr24-validation-plan.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompts
> Now, the RING is complete, we need to start a validation campaign:
> - a) detector material Geant3 vs Geant4 (divided into subdetectors)
> - b) hit positions Geant3 vs Geant4 (divided nto subdetectors)
>
> Both to be done w/o field, plan that out for me - we want to plot these of course accrodingly
>
> Great - set it off, I think you missed a merged PR already, so your numbering might change - but not the plan

### Conversation Summary & Decisions
- Audited all locally mounted CVMFS/EOS archives and Spack libraries on macOS `arm64`:
  - Discovered native Apple Silicon CERNLIB **GEANT 3.21 (`libgeant321.a`, `12.8 MB`)** on `/cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/cern/pro/lib/libgeant321.a` alongside Homebrew `gfortran`, enabling **direct native `arm64` GEANT 3.21 execution** on `/cvmfs/opal.cern.ch/db/fullg142.fxinit` (zero Docker required for OPAL Pilot #1!).
  - Verified native Apple Silicon **DELSIM** (`simrun36` at `/cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/bin/simrun36`), 32-bit x86 **GALEPH** (`gal309.3` on `/cvmfs/aleph.cern.ch/i386_redhat42/gal/`), and L3 EOS `db/99` (`l3_1999.sqlite` for SQLite → GEANT 3.21 + NIM A benchmarks).
  - Verified Spack DD4hep stack (`ddsim`, `materialScan`, `geoPluginRun`, `ROOT 6.40.04`, `podio`, `edm4hep`, `numpy`).
- Synced `origin/main` (`87253fb`, noting PR #23 `lepacy-promo-event-display` was merged), created branch `validation-plan`, and authored `validation/PLAN.md` and `validation/README.md` specifying:
  - Deterministic field-free (`B = 0`) ray tables (`grid_1d` `180 × 36`, `grid_2d` `180 × 72`, and 2,000/1,000 hit-validation rays) shared identically between G3 and G4.
  - **Part (a):** subdetector-resolved `path_mm`, `x0_frac` ($X/X_0$), and `l0_frac` ($\lambda/\lambda_I$) CSV schema + stacked plots, per-subdetector small-multiples grids, 2D $(\theta, \phi)$ residual heatmaps, and 4-detector LEP Ring summary.
  - **Part (b):** Mode B1 exact geantino sensitive-crossing matching ($\Delta r, \Delta z, r\Delta\phi, |\Delta\vec{x}|$ + matching efficiency) + Mode B2 full `45 GeV` $\mu^-$ `ddsim` EDM4hep readout validation + $(r,z)/(x,y)$ hit X-rays, residual histograms, angular trend plots, and quantitative PASS/WARN/FAIL scorecards.
  - Phased roadmap: **PR #24 (`validation-plan`)**, **PR #25 (`validation-framework-opal`)**, **PR #26 (`validation-delphi`)**, **PR #27 (`validation-aleph`)**, and **PR #28 (`validation-l3-summary`)**.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #24)
- **Single-PR input tokens:** 28,426 uncached (+ 2,025,845 cache read = 2,054,271 total input)
- **Single-PR output tokens:** 15,626

- **Source:** Summed across 7 `PLANNER_RESPONSE` steps (steps 2048–2066) in the Antigravity session `transcript.jsonl` from the validation-campaign prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** — CVMFS/EOS/Spack read-only audit (`libgeant321.a`, `simrun36`, `gal309.3`, `gfortran`, `ddsim`, `materialScan`, `ROOT`, `podio`, `edm4hep`, `numpy`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR listing & creation
