# LEPacy Geant3 vs Geant4 Validation (`lepacy/validation`)

Field-free (`B = 0`) cross-validation of all four revived LEP detectors (**ALEPH**, **DELPHI**, **L3**, **OPAL**) comparing legacy **GEANT 3.21 / DELSIM** against **DD4hep / Geant4 (`ddsim`)**:

- **(a) Material Budget:** subdetector-resolved geometric path length ($\Delta s$), radiation lengths ($X/X_0$), and nuclear interaction lengths ($\lambda/\lambda_I$) vs $\theta$ and in 2D $(\theta, \phi)$.
- **(b) Hit Positions:** subdetector-resolved 1-to-1 sensitive-volume crossing residuals ($\Delta r, \Delta z, r\Delta\phi, |\Delta\vec{x}|$) and full EDM4hep `ddsim` MIP hit-map overlays.

## Contents

- [`PLAN.md`](PLAN.md) — Full campaign architecture, local GEANT 3.21 / DELSIM / GALEPH engine audit, deterministic ray/output schemas, plotting suite, pass/fail tolerances, and phased PR roadmap (PR #24–#28).
- *(PR #25 — upcoming)* `tools/lepacy_val/` — Shared ray generator, field-free Geant4 runner, residual matcher, standardized `matplotlib` plotting suite, and unit tests.
- *(PR #25 — upcoming)* `g3/` — Native Apple Silicon CERNLIB GEANT 3.21 (`libgeant321.a`) driver reading OPAL `.fxinit`, ALEPH `GSAVE('INIT')`, and canonical LEPacy SQLite DBs.
- *(PR #25–#28 — upcoming)* `reports/<detector>/` — Validation scorecards and publication-grade comparison plots.
