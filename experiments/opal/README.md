# OPAL in DD4hep (`lepacy/experiments/opal`)

Reviving the **OPAL** (*Omni-Purpose Apparatus for LEP*) experiment at LEP in **DD4hep** / **Geant4 (`ddsim`)** from the authoritative GOPAL GEANT3 ZEBRA FZ geometry dumps (`fullg124.fzinit`–`fullg142.fxinit`) and GOPAL 1.44 Fortran sources preserved on `/cvmfs/opal.cern.ch`, feeding the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Architecture, measured `/cvmfs/opal.cern.ch` inventory (`fullg142.fxinit` & `gopag144.car`), ZEBRA FZ decoding strategy, 17-subdetector EDM4hep readout plan, and phased roadmap.
- [`tools/gopal2db/`](tools/gopal2db/) — Pure-Python CERNLIB ZEBRA FZ reader (`zebra_fz.py`, supporting both Exchange `.fxinit` and Native `.fzinit` modes) + GEANT3 `INIT` decoder (`geant3_zebra.py`) + OPAL → canonical LEPacy SQLite converter (`converter.py`, `cli.py`) covering **100% of OPAL** (`SI`, `CV`, `CJ`, `CZ`, `TB`, `TE`, `PB`, `PE`, `EB`, `EE`, `HB`, `HE`, `HP`, `MB`, `ME`, `FD`, `SW`, `BP`, `CO`, `OPAL`).
- [`compact/OPAL.xml`](compact/OPAL.xml) — DD4hep compact XML description invoking the shared `LepacySQLiteDetector` plugin with **17 dedicated per-subdetector EDM4hep readouts** (`SIHits`, `CVHits`, `CJHits`, `CZHits`, `TBHits`, `TEHits`, `PBHits`, `PEHits`, `EBHits`, `EEHits`, `HBHits`, `HEHits`, `HPHits`, `MBHits`, `MEHits`, `FDHits`, `SWHits`) + passive support & `0.435 T` warm solenoid (`OPAL_Support`).
- [`display/opal.toml`](display/opal.toml) — Classic LEP poster Nodehammer 3D display style configuration (`$LEPACY_OPAL_DISPLAY_STYLE`).
- [`tests/`](tests/) — Self-contained synthetic Exchange + Native ZEBRA FZ unit tests (`test_gopal2db.py`, no CVMFS required).
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).

## Quick Start: ZEBRA FZ → SQLite → DD4hep / `ddsim`

### 1. Build and activate LEPacy

```bash
cmake -S . -B build
cmake --build build -j
ctest --test-dir build --output-on-failure
source build/thislepacy.sh
```

### 2. Convert OPAL ZEBRA FZ Dumps to LEPacy SQLite

Inspect any OPAL `fullg*.fxinit` or `fullg*.fzinit` geometry dump:

```bash
python3 -m gopal2db inspect \
  /cvmfs/opal.cern.ch/db/fullg142.fxinit
```

Convert **LEP2 final (`fullg142.fxinit`)** or **LEP1 (`fullg134.fzinit`)** into canonical LEPacy SQLite:

```bash
python3 -m gopal2db convert \
  /cvmfs/opal.cern.ch/db/fullg142.fxinit \
  -o /tmp/opal_fullg142.sqlite \
  --validate
```

### 3. Verify geometry, magnetic field, and run `ddsim`

```bash
# 1. Standalone C++ DD4hep builder check & 0.435 T solenoid check
lepacy_dd4hep_check \
  --db /tmp/opal_fullg142.sqlite \
  --experiment opal \
  --tag opal_fullg142 \
  --expect-bz 0.435

# 2. Compact XML validation via geoPluginRun
OPAL_SQLITE_DB=/tmp/opal_fullg142.sqlite \
geoPluginRun -input "$LEPACY_OPAL_COMPACT" \
  -plugin DD4hep_DetectorCheck -geometry -structure

# 3. Full Geant4 simulation via ddsim (writes all 17 per-subdetector EDM4hep collections)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
OPAL_SQLITE_DB=/tmp/opal_fullg142.sqlite \
ddsim --compactFile "$LEPACY_OPAL_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 20 --outputFile /tmp/opal_sim.edm4hep.root
```

## 3D Display (Nodehammer)

```bash
python3 -m lepacy_display pack /tmp/opal_fullg142.sqlite -o /tmp/opal_fullg142.nhproj
nodehammer viewer open /tmp/opal_fullg142.nhproj --angle-cut --cut-start 0 --cut-end 90
```

## Running Tests

```bash
PYTHONPATH=common/python:experiments/opal/tools python3 -m unittest discover -s experiments/opal/tests -v
```
