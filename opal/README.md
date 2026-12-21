# OPAL in DD4hep (`lepacy/opal`)

Reviving the **OPAL** (*Omni-Purpose Apparatus for LEP*) experiment at LEP in **DD4hep** / **Geant4 (`ddsim`)** from the authoritative GOPAL GEANT3 ZEBRA FZ geometry dumps (`fullg124.fzinit`–`fullg142.fxinit`) and GOPAL 1.44 Fortran sources preserved on `/cvmfs/opal.cern.ch`, feeding the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Architecture, measured `/cvmfs/opal.cern.ch` inventory (`fullg142.fxinit` & `gopag144.car`), ZEBRA FZ decoding strategy, 17-subdetector EDM4hep readout plan, and phased roadmap.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Phase 1 — upcoming)* `tools/gopal2db/` — Pure-Python CERNLIB ZEBRA FZ Exchange/Native reader + GEANT3 → canonical LEPacy SQLite converter + self-contained unit tests (`tests/`).
- *(Phase 2 — upcoming)* `compact/OPAL.xml` with 17 per-subdetector EDM4hep readouts + `ddsim` & CTest integration.
