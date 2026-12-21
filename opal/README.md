# OPAL in DD4hep (`lepacy/opal`)

Reviving the **OPAL** (*Omni-Purpose Apparatus for LEP*) experiment at LEP in **DD4hep** / **Geant4 (`ddsim`)** from the authoritative GOPAL GEANT3 ZEBRA FZ geometry dumps (`fullg124.fzinit`–`fullg142.fxinit`) and GOPAL 1.44 Fortran sources preserved on `/cvmfs/opal.cern.ch`, feeding the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Architecture, measured `/cvmfs/opal.cern.ch` inventory (`fullg142.fxinit` & `gopag144.car`), ZEBRA FZ decoding strategy, 17-subdetector EDM4hep readout plan, and phased roadmap.
- [`tools/gopal2db/`](tools/gopal2db/) — Pure-Python CERNLIB ZEBRA FZ reader (`zebra_fz.py`, supporting both Exchange `.fxinit` and Native `.fzinit` modes) + GEANT3 `INIT` decoder (`geant3_zebra.py`) + OPAL → canonical LEPacy SQLite converter (`converter.py`, `cli.py`) covering **100% of OPAL** (`SI`, `CV`, `CJ`, `CZ`, `TB`, `TE`, `PB`, `PE`, `EB`, `EE`, `HB`, `HE`, `HP`, `MB`, `ME`, `FD`, `SW`, `BP`, `CO`, `OPAL`).
- [`tests/`](tests/) — Self-contained synthetic Exchange + Native ZEBRA FZ unit tests (`test_gopal2db.py`, no CVMFS required).
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).
- *(Phase 2 — upcoming)* `compact/OPAL.xml` with 17 per-subdetector EDM4hep readouts + `ddsim` & CTest integration.

## Converting OPAL ZEBRA FZ Dumps to LEPacy SQLite

Inspect any OPAL `fullg*.fxinit` or `fullg*.fzinit` geometry dump:

```bash
PYTHONPATH=common/python:opal/tools python3 -m gopal2db inspect \
  /cvmfs/opal.cern.ch/db/fullg142.fxinit
```

Convert **LEP2 final (`fullg142.fxinit`)** or **LEP1 (`fullg134.fzinit`)** into canonical LEPacy SQLite:

```bash
PYTHONPATH=common/python:opal/tools python3 -m gopal2db convert \
  /cvmfs/opal.cern.ch/db/fullg142.fxinit \
  -o /tmp/opal_fullg142.sqlite \
  --validate
```

Verify directly in the shared C++ DD4hep check binary:

```bash
./build/bin/lepacy_dd4hep_check \
  --db /tmp/opal_fullg142.sqlite \
  --experiment opal \
  --tag opal_fullg142 \
  --expect-bz 0.435
```

## Running Tests

```bash
PYTHONPATH=common/python:opal/tools python3 -m unittest discover -s opal/tests -v
```
