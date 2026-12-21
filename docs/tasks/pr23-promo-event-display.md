# Task Artifact: PR #23 — promo-event-display

- **PR:** #23
- **Branch:** `lepacy-promo-event-display`
- **Date:** 2026-12-21
- **Detector / Scope:** `lepacy` (`docs/site/`, `docs/site/data/`, `docs/site/js/displays/`)

## Task (Prompt & Conversation)

### Verbatim User Prompts
> Great, now there is a events/promo directory, and we want to achieve the following:
> - use the events (and or the recipe= generated in software/events and simulate reference events in ALEPH, DELPHI, OPAL
> - take one reference-year detector for the LEP1 period for the Z-pole and one-year LEP2 detector for the second, 10 events each (per detector per period, best if they are pseudo-rapidity central events)
> - save the key4hep output in the events/promo as aleph_<period> .. and so on
> - write a converter for displaying the events
>
> Then plan:
> - write a converter to display the events accordingly in the github event displays
> - this may need some very dummy reconstruction (e.g. dbscan clustering in the calorimeter to write calorimeter towers)

> And foresee that we add L3 soon to this.

> Yes, but before, include L3 (it is now merged as a DD4hep detector):
> - complete the databases for the periods
> - add it as a viewing option
> - add it as a simulation option

> I love them, please commit them

### Conversation Summary & Decisions
- Curated 10 central-barrel ($|\eta| < 0.85$, avoiding the $|\eta| < 0.12$ central half-barrel crack for 2-body dileptons) iconic LEP1 ($91.2\text{ GeV}$: $4\times Z\to q\bar{q}$, $2\times Z\to b\bar{b}$, $2\times Z\to\mu^+\mu^-$, $1\times Z\to e^+e^-$, $1\times Z\to\tau^+\tau^-$) and 10 iconic LEP2 ($206.7\text{ GeV}$: $4\times W^+W^-\to 4j$, $3\times W^+W^-\to q\bar{q}'\ell\nu$, $1\times Z^0Z^0\to 4\ell$, $2\times ZH\;(m_H=115\text{ GeV}, H\to b\bar{b})$) HepMC3 events using Pythia 8.317.
- Built full historical period SQLite databases for ALEPH (14 periods), DELPHI (10 periods), OPAL (17 periods), and L3 (11 periods from CERN EOS DBL3/RZ) — 52/52 validated OK — and simulated 10 LEP1 + 10 LEP2 reference events in Geant4 via `ddsim --enableDetailedShowerMode` (with nominal LEP beamspot smearing) across all four detectors:
  - **ALEPH:** `1994` (`aleph_199400`) & `2000` (`aleph_200000`)
  - **DELPHI:** `1994` (`v94c_94`) & `2000` (`va0u_99`)
  - **OPAL:** `1995` (`opal_fullg134`) & `2000` (`opal_fullg142`)
  - **L3:** `1994` (`l3_1994`) & `2000` (`l3_2000`)
- Implemented a Key4hep EDM4hep $\to$ Display JSON converter (`lepacy.display.v1`) performing analytical helical charged-track tracing grounded in `SimTrackerHits`, projective $(\phi, \eta)$ calorimeter tower aggregation from 3D `CaloHitContribution::stepPosition` deposits with per-detector sampling-fraction calibration, zero-dependency wrapped-$\Delta\phi$ angular DBSCAN clustering, and 3 cm voxel-deduplicated muon chamber hit extraction.
- Staged the 8 compact JSON event packs + `index.json` (~2.0 MB total) in `docs/site/data/` (keeping the large `.edm4hep.root` files outside git).
- Wired all four authentic late-1980s/1990s event display panels (`OPAL GROPE`, `DELPHI DELGRA`, `ALEPH DALI_F1`, `L3 REL3_PLOT`) with:
  - Shared radial-ring projection and tower rendering helper (`docs/site/js/displays/common.js`),
  - Per-detector event overlays and live header/status telemetry (`opal.js`, `delphi.js`, `aleph.js`, `l3.js`),
  - Motif control-bar period switcher (`LEP1 91.2 GeV` / `LEP2 206.7 GeV`), `<`/dropdown/`>` event navigation (plus `←`/`→` keyboard shortcuts), `EMPTY` toggle, and `TRACKS`/`CALO`/`MUONS` layer toggles (`index.html`, `style.css`, `main.js`),
  - Live `PROBE>` inspection of hovered tracks ($p_T, p, \eta$, hit count) and DBSCAN calorimeter clusters ($E, E_T, \eta, N_{\text{towers}}$).
- Visually verified all four panels live in the built-in browser at `1280x960` across LEP1 (`Z -> q qbar`, `Z -> mu+ mu-`) and LEP2 (`W+W- -> 4 jets`, `Z H 115 GeV`) with zero console/page errors, and applied header-safe viewport clipping in `opal.js`/`aleph.js` plus dynamic canvas `aria-label` updates in `main.js`.

## Model Used
- Gemini Neon (High) (plus Flash browser subagent for live visual verification)

## Tokens Used (PR #23)
- **Single-PR input tokens:** 234,927 uncached (+ 16,999,002 cache read = 17,233,929 total input)
- **Single-PR output tokens:** 80,273
- **Breakdown / notes:** Summed across 53 `PLANNER_RESPONSE` entries in `transcript.jsonl` covering the promo simulation, L3 integration, converter, and GitHub Pages display work up to provenance generation (cumulative session across earlier Pythia/database tasks: 701,625 uncached + 24,334,155 cache read input, 150,408 output).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Spack externals (`/Users/salzburg/Documents/work/externals/ci-dependencies`):** `dd4hep@1.38` (`+edm4hep+hepmc3`), `geant4@11.4.3`, `edm4hep@1.2`, `podio@1.9`, `root@6.40.04`, `pythia8@8.317` (`+hepmc3`), `hepmc3@3.3.1`, `python@3.14.10`
- **Archives:** `/cvmfs/aleph.cern.ch`, `/cvmfs/delphi.cern.ch`, `/cvmfs/opal.cern.ch`, `/Users/salzburg/eos/experiment/l3/castor2015/db/{90..99,00}`
- **Local preview & browser verification:** `python3 -m http.server 8765 --bind 127.0.0.1 --directory lepacy/docs/site` + built-in Browser Subagent at `1280x960` (0 console/page errors across LEP1 & LEP2)
- **Git & GitHub CLI (`gh`)**
