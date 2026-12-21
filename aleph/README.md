# ALEPH in DD4hep (`lepacy/aleph`)

Reviving the **ALEPH** (*Apparatus for LEP pHysics*) experiment at LEP in **DD4hep** / **Geant4 (`ddsim`)** from the authoritative ADBSCONS database and GALEPH 3.09 geometry routines preserved on `/cvmfs/aleph.cern.ch`, feeding the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Phased architecture, measured `adbs314.daf` & `gal309/geom/` inventory, GEANT3 shape/sensitivity mapping, and validation roadmap.
- [`tools/galeph2db/`](tools/galeph2db/) — Pure-Python ADBSCONS (`adbs314.daf`) BOS DAF reader + virtual GEANT3 builder + full ALEPH subdetector suite (`BP`, `VD`, `IT`, `TP`, `EC`, `LC`, `SI`, `CO`, `QU`, `HC`, `MU`) → canonical LEPacy SQLite converter.
- [`tests/`](tests/) — Self-contained unit tests for `galeph2db` (no CVMFS required).
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Upcoming)* `compact/ALEPH.xml` with per-subdetector EDM4hep readouts + `ddsim` & CTest integration.

## Converting ALEPH ADBSCONS to LEPacy SQLite

List available `ADBR` historical epochs (1989–2000):

```bash
PYTHONPATH=common/python:aleph/tools python3 -m galeph2db list-epochs \
  /cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf
```

Convert the **complete ALEPH detector** for **LEP2 final (`200000`)** or **LEP1 Z-pole (`199400`)**:

```bash
PYTHONPATH=common/python:aleph/tools python3 -m galeph2db convert \
  /cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf \
  -o /tmp/aleph_2000.sqlite \
  --period 200000 \
  --validate
```

Verify directly in the shared C++ DD4hep check binary:

```bash
./build/bin/lepacy_dd4hep_check \
  --db /tmp/aleph_2000.sqlite \
  --experiment aleph \
  --tag aleph_200000 \
  --expect-bz 1.5
```

## Running Tests

```bash
PYTHONPATH=common/python:aleph/tools python3 -m unittest discover -s aleph/tests -v
```
