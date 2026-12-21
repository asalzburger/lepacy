# Task Artifact: PR #20 — l3-dbl3-plan

- **PR:** #20
- **Branch:** `l3-dbl3-plan`
- **Date:** 2026-12-21
- **Detector / Scope:** `l3` (`l3/PLAN.md`, `l3/README.md`, `l3/tasks/pr20-dbl3-plan.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompts
> Will any of this help `/User/salzburg/eos/experiment/l3/castor2015` ?
>
> Please PR #19 was merged, so please make a new planning PR20

### Conversation Summary & Decisions
- Inspected the newly mounted CERN EOS L3 archive at `/Users/salzburg/eos/experiment/l3/castor2015` and discovered 11 years (`db/90`–`db/99`, `db/00`) of authentic CERN L3 **DBL3 / CERNLIB ZEBRA RZ** calibration, geometry, and optical survey databases.
- Decoded the CERNLIB ZEBRA RZ Exchange-mode binary format (`LREC = 1024`, 6-bit packed 4-word directory names, multi-record directory chains, 4-word cycle entries with `(IREC, IP1, ICYC, NWORDS)` + continuation `IREC2`, and ZEBRA bank payloads) in pure Python across all seven readable databases (`db/99/{ecal,hcal,much,tech,vsmd,flum}` + `db/00/scnt`, totaling ~390 MB and 1,285 RZ directories).
- Extracted and verified live as-built 1999 L3 geometry & survey data directly from the binary EOS banks:
  - **`ecal` (`/DBEC`):** `/DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA,PHI}` (exact ±z 24-ring barrel front/back crystal radii `522.31–778.12+ mm`, `240.0 mm` crystal length, and 17-ring endcap coordinates) + `/DBEC/EGAP/GEOM` (`r = 944.6 / 927.9 mm`, `θ = 0.6955 / 0.6942 rad`).
  - **`hcal` (`/DBHC`):** `/DBHC/HCBAR/HCBGEOM/{RINGGEOM,BARPOS,CELLPOS}` (9 barrel ring survey positions & global shift `(-1.1, -0.8, +2.2) mm`), `/DBHC/HCMUF/{PARA/GEOM,SURV}` (Muon Filter), `/DBHC/HCAP/HMAP/TOWRAD` (HCAL Endcaps).
  - **`much` (`/DBMU`):** `/DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER` (exact 10 µm optical survey radii **`MI = 2730.0 mm`**, **`MM = 3756.0 mm`**, **`MO = 5225.0 mm`**), `OCTSURV`/`ZSURVEY`/`XSHIMS`, and `/DBMU/CONSTANT/FB/GEOCHAM/1` (Forward-Backward Muon Spectrometer).
  - **`tech` (`/DBTE`):** `/DBTE/GEOMETRY/FTC/1` + `READOUT` & `WIRES` tables.
  - **`vsmd` (`/DBVS`):** `/DBVS/ALIGNMENT/ALPAR/1` (real 6-DOF SMD alignment parameters).
  - **`flum` (`/DBFL`):** `/DBFL/SILICON/GEOMETRY/1` (`z = 2700.0 mm`, `11.25°` 32-sector pitch), `/DBFL/BGO/SURVEY/1` (`r_in = 68.0 mm`, `z = -2868.38 mm`), `/DBFL/SILICON/{SURVEY,BEAMPIPE,SILBGO}/1`.
- Synced with merged `origin/main` (`6441877`, containing PR #19), branched `l3-dbl3-plan`, and updated `l3/PLAN.md` and `l3/README.md` to upgrade L3 to a **Hybrid DBL3/RZ + NIM A** architecture (`--dbl3-dir` for live as-built EOS builds + `--mode parametric` offline fallback for CI/CTest without EOS), scoped into **PR #21 (`l3-dbl3-builder`)** and **PR #22 (`l3-compact-ddsim`)**.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #20)
- **Single-PR input tokens:** 248,364 uncached (+ 9,017,595 cache read = 9,265,959 total input)
- **Single-PR output tokens:** 46,737

- **Source:** Summed across 38 `PLANNER_RESPONSE` steps (steps 1802–1892) in the Antigravity session `transcript.jsonl` from the EOS discovery prompt through writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with system Python `3` — pure-Python CERNLIB ZEBRA RZ Exchange-mode directory walker & bank decoder run against `/Users/salzburg/eos/experiment/l3/castor2015/db/{99,00,94}/*`
- **CERN EOS mount:** `/Users/salzburg/eos/experiment/l3/castor2015/`
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
