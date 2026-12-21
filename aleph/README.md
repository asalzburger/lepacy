# ALEPH in DD4hep (`lepacy/aleph`)

Reviving the **ALEPH** (*Apparatus for LEP pHysics*) experiment at LEP in **DD4hep** / **Geant4 (`ddsim`)** from the authoritative ADBSCONS database and GALEPH 3.09 geometry routines preserved on `/cvmfs/aleph.cern.ch`, feeding the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Phased architecture, measured `adbs314.daf` & `gal309/geom/` inventory, GEANT3 shape/sensitivity mapping, and validation roadmap.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Upcoming)* `tools/galeph2db/` — Pure-Python ADBSCONS (`adbs314.daf`) + GALEPH GEANT3 → canonical LEPacy SQLite converter.
- *(Upcoming)* `compact/ALEPH.xml` — DD4hep compact wrapper invoking the shared `LepacySQLiteDetector` plugin with per-subdetector EDM4hep readouts (`VDHits`, `ITCHits`, `TPCHits`, `ECALHits`, `HCALHits`, `MUONHits`, `LCALHits`, `SCALHits`).
- *(Upcoming)* `tests/` — Self-contained unit tests and fixtures for `galeph2db`.
