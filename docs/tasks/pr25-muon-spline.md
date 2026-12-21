# Task Artifact: PR #25 — muon-spline

- **PR:** #25
- **Branch:** `lepacy-muon-spline`
- **Date:** 2026-12-21
- **Detector / Scope:** `lepacy` (`docs/site/data/`)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> Style adjustments:
> since the field in the muon system is practically 0 for Opal, delphi, Aleph - currently a bent muon bends away from the muon hits, a way out of this could be: draw muon in tracker and muon system, then spline connect

### Conversation Summary & Decisions
- Verified exact solenoid outer radii from the canonical SQLite `magnetic_fields` tables:
  - **ALEPH:** $B_z = 1.50\text{ T}$ inside $r_{\max} = 264.7\text{ cm}$ ($0\text{ T}$ outside)
  - **DELPHI:** $B_z = 1.23\text{ T}$ inside $r_{\max} = 260.0\text{ cm}$ ($0\text{ T}$ outside)
  - **OPAL:** $B_z = 0.435\text{ T}$ inside $r_{\max} = 203.75\text{ cm}$ ($0\text{ T}$ outside)
  - **L3:** $B_z = 0.50\text{ T}$ inside $r_{\max} = 593.0\text{ cm}$ (encloses the barrel muon spectrometer)
- Updated the EDM4hep $\to$ Display JSON converter (`edm4hep_to_display.py`) to link each muon `MCParticle` to its matched Geant4 muon-chamber hits (`MBHits`, `MUBHits`, `MUONHits`) and construct physically accurate 3-segment muon trajectories for field-free outer muon systems (**OPAL, DELPHI, ALEPH**):
  1. Analytical helix inside the inner solenoid/tracker ($r \le \min(r_{\text{tracker}}, r_{\text{coil}})$),
  2. Smooth $C^1$ cubic Hermite spline bridging the coil exit position & tangent to the muon-system entry,
  3. Straight fitted tracklet passing directly through the radially-ordered Geant4 muon-chamber station hits (or straight coil-exit tangent ray when a muon falls in a chamber gap).
- Kept **L3** on a single smooth analytical helix inside its $0.50\text{ T}$ magnetized muon spectrometer (`r <= 593 cm`), avoiding piecewise station deflection from single delta-ray hits.
- Regenerated all 8 LEP1/LEP2 display JSON packs in `docs/site/data/`, verified median muon-hit residuals (`0.2–4.5 cm` on matched tracks), and visually verified LEP2 Event #07 (`W+W- -> q qbar' l nu`) and LEP1 Event #07 (`Z -> mu+ mu-`) in the live 4-panel browser display with 0 console/page errors.

## Model Used
- Gemini Neon (High) (plus Flash browser subagent for live visual verification)

## Tokens Used (PR #25)
- **Single-PR input tokens:** 47,269 uncached (+ 5,907,219 cache read = 5,954,488 total input)
- **Single-PR output tokens:** 22,043
- **Breakdown / notes:** Summed across 14 `PLANNER_RESPONSE` entries in `transcript.jsonl` from the style-adjustment prompt up to provenance generation.

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Spack externals (`/Users/salzburg/Documents/work/externals/ci-dependencies`):** `podio@1.9`, `edm4hep@1.2`, `python@3.14.10`
- **Local preview & browser verification:** `python3 -m http.server 8765 --bind 127.0.0.1 --directory lepacy/docs/site` + built-in Browser Subagent at `1280x960`
- **Git & GitHub CLI (`gh`)**
