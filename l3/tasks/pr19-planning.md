# Task Artifact: PR #19 — l3-planning

- **PR:** #19
- **Branch:** `l3-planning`
- **Date:** 2026-12-21
- **Detector / Scope:** `l3` (`l3/PLAN.md`, `l3/README.md`, `l3/tasks/pr19-planning.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Head on to L3! I will review OPAL in the meantime.

### Conversation Summary & Decisions
- Synced `main` (`ebc2f58`, containing merged PR #18 `opal-compact-ddsim`) and branched `l3-planning` to prepare the L3 → DD4hep revival plan for sign-off.
- Verified local CVMFS mounts (`/cvmfs/` has `aleph.cern.ch`, `delphi.cern.ch`, `opal.cern.ch`, `sft.cern.ch`, `cvmfs-config.cern.ch`; no public `l3.cern.ch`) and searched public CERN/GitHub/GitLab/DPHEP indices, confirming `SIL3` source/ZEBRA dumps are not publicly published online.
- Gathered the exact published engineering specifications of every L3 subdetector from the peer-reviewed L3 construction & LEP2 upgrade papers (*NIM A 289 (1990) 35–102*, *A 351 (1994) 300* SMD, *A 340 (1994) 473* & *A 381 (1996) 236* BGO endcaps & SLUM/LUMI, *A 383 (1996) 342* FBSM, *A 406 (1998) 227* EGAP).
- Authored `l3/PLAN.md` and `l3/README.md` proposing a **dual-track architecture**:
  - **Track A (Immediate, zero CVMFS dependency):** Pure-Python publication-grade parametric builder (`l3/tools/l3geo2db/`) implementing both `l3_lep2` (1996–2000) and `l3_lep1` (1990–1992) across **11 active subdetectors** (`SMD`, `TEC` + Z-chamber, `BGO` 7,680 barrel + 3,054 endcap pointing crystals, `EGAP`, `SCNT`, `HCAL` uranium/PWC barrel + endcaps, `MUFT`, `MUB` MI/MM/MO octants, `MUF` FI/FM/FO, `LUMI` 2×304 BGO, `SLUM` 3-layer Si) + passive structures (`BP`, `STUB`, octagonal `MAGN` yoke & `0.5 T` solenoid enclosing the entire barrel muon spectrometer).
  - **Track B (Drop-in `SIL3` ZEBRA compatibility):** Ready to plug into our reusable `zebra_fz.py` reader whenever an archived `SIL3` ZEBRA `GSAVE('INIT')` dump becomes available from CERN DPHEP, targeting the exact same `l3` SQLite schema and `L3.xml` compact readouts.
- Structured into 2 crisp implementation PRs: **Phase 1 (`PR #20: l3-geometry-builder`)** and **Phase 2 (`PR #21: l3-compact-ddsim`)**.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #19)
- **Single-PR input tokens:** 37,264 uncached (+ 3,549,754 cache read = 3,587,018 total input)
- **Single-PR output tokens:** 9,932

- **Source:** Summed across 8 `PLANNER_RESPONSE` steps (steps 1751–1782) in the Antigravity session `transcript.jsonl` from the PR #19 prompt right up to writing this artifact (excludes final commit/push/`gh pr create` steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with system Python `3`
- **Web search (`search_web`):** L3 NIM A instrumentation papers & CERN DPHEP `SIL3` availability check
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
