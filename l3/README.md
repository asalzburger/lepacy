# L3 in DD4hep (`lepacy/l3`)

Reviving the **L3** experiment at CERN's LEP collider in **DD4hep** / **Geant4 (`ddsim`)** via a **Hybrid DBL3/RZ + NIM A** pipeline that reads the real CERN EOS L3 **DBL3 / CERNLIB ZEBRA RZ** geometry and optical survey databases (`/eos/experiment/l3/castor2015/db/{90..99,00}/`) alongside the L3 construction & LEP2 upgrade engineering papers (*NIM A 289 (1990)*, *A 351 (1994)*, *A 381 (1996)*, *A 383 (1996)*, *A 406 (1998)*) into the shared LEPacy SQLite → DD4hep architecture (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Verified CERN EOS DBL3/ZEBRA RZ database inventory, hybrid DBL3 + NIM A architecture, 11-subdetector EDM4hep readout map, `0.5 T` magnet/support-tube layout, and phased roadmap.
- [`tools/l3geo2db/`](tools/l3geo2db/) — Pure-Python CERNLIB ZEBRA RZ Exchange-mode reader (`dbl3_rz.py`) + hybrid/parametric L3 geometry builder → canonical LEPacy SQLite converter (`materials.py`, `subdetectors.py`, `converter.py`, `cli.py`).
- [`tests/`](tests/) — Self-contained unit tests (`test_l3geo2db.py`) verifying synthetic ZEBRA RZ binary reading, cross-record continuation banks, and full `lep2`/`lep1`/`1994` SQLite generation with zero EOS dependency.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Phase 2 — upcoming)* `compact/L3.xml` with 11 dedicated per-subdetector EDM4hep readouts + `ddsim` & CTest integration.

## Quick Start (`l3geo2db`)

```bash
export PYTHONPATH="$PWD/common/python:$PWD/l3/tools"

# 1) Build from real CERN EOS DBL3/RZ databases (1999 LEP2 as-built)
python3 -m l3geo2db build \
  --dbl3-dir /Users/salzburg/eos/experiment/l3/castor2015/db/99 \
  -o /tmp/l3_1999.sqlite --validate

# 2) Build offline without EOS (parametric nominal mode: lep2, 1994, or lep1)
python3 -m l3geo2db build --mode parametric --epoch lep2 \
  -o /tmp/l3_lep2.sqlite --validate

# 3) Inspect any CERN EOS DBL3 year directory or single ZEBRA RZ file
python3 -m l3geo2db inspect /Users/salzburg/eos/experiment/l3/castor2015/db/99
python3 -m l3geo2db inspect /Users/salzburg/eos/experiment/l3/castor2015/db/99/much \
  --dir /DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER
```
