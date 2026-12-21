# L3 in DD4hep (`lepacy/l3`)

Reviving the **L3** experiment at CERN's LEP collider in **DD4hep** / **Geant4 (`ddsim`)** via a publication-grade parametric builder faithful to the L3 construction and LEP2 upgrade instrumentation papers (*NIM A 289 (1990)*, *A 351 (1994)*, *A 381 (1996)*, *A 383 (1996)*, *A 406 (1998)*) — and architected for drop-in compatibility with archived `SIL3` ZEBRA FZ dumps via the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Source availability assessment, published L3 engineering specifications, 11-subdetector EDM4hep readout map, `0.5 T` magnet/support-tube layout, and phased roadmap.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Phase 1 — upcoming)* `tools/l3geo2db/` — Pure-Python parametric L3 LEP2 & LEP1 geometry builder → canonical LEPacy SQLite converter + unit tests (`tests/`).
- *(Phase 2 — upcoming)* `compact/L3.xml` with 11 dedicated per-subdetector EDM4hep readouts + `ddsim` & CTest integration.
