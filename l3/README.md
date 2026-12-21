# L3 in DD4hep (`lepacy/l3`)

Reviving the **L3** experiment at CERN's LEP collider in **DD4hep** / **Geant4 (`ddsim`)** via a **Hybrid DBL3/RZ + NIM A** pipeline that reads the real CERN EOS L3 **DBL3 / CERNLIB ZEBRA RZ** geometry and optical survey databases (`/eos/experiment/l3/castor2015/db/{90..99,00}/`) alongside the L3 construction & LEP2 upgrade engineering papers (*NIM A 289 (1990)*, *A 351 (1994)*, *A 381 (1996)*, *A 383 (1996)*, *A 406 (1998)*) into the shared LEPacy SQLite → DD4hep architecture (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Verified CERN EOS DBL3/ZEBRA RZ database inventory, hybrid DBL3 + NIM A architecture, 11-subdetector EDM4hep readout map, `0.5 T` magnet/support-tube layout, and phased roadmap.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Phase 1 — upcoming)* `tools/l3geo2db/` — Pure-Python CERNLIB ZEBRA RZ DBL3 reader (`dbl3_rz.py`) + hybrid/parametric L3 geometry builder → canonical LEPacy SQLite converter + unit tests (`tests/`).
- *(Phase 2 — upcoming)* `compact/L3.xml` with 11 dedicated per-subdetector EDM4hep readouts + `ddsim` & CTest integration.
