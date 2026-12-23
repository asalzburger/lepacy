# ALEPH in DD4hep (`lepacy/experiments/aleph`)

Reviving the **ALEPH** (*Apparatus for LEP pHysics*) experiment at LEP in **DD4hep** / **Geant4 (`ddsim`)** from the authoritative ADBSCONS database and GALEPH 3.09 geometry routines preserved on `/cvmfs/aleph.cern.ch`, feeding the shared LEPacy SQLite → DD4hep pipeline (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Phased architecture, measured `adbs314.daf` & `gal309/geom/` inventory, GEANT3 shape/sensitivity mapping, and validation roadmap.
- [`tools/galeph2db/`](tools/galeph2db/) — Pure-Python ADBSCONS (`adbs314.daf`) BOS DAF reader + virtual GEANT3 builder + full ALEPH subdetector suite (`BP`, `VD`, `IT`, `TP`, `EC`, `LC`, `SI`, `CO`, `QU`, `HC`, `MU`) → canonical LEPacy SQLite converter.
- [`compact/ALEPH.xml`](compact/ALEPH.xml) — DD4hep compact XML description invoking the shared `LepacySQLiteDetector` plugin with 8 dedicated per-subdetector EDM4hep readouts (`VDHits`, `ITCHits`, `TPCHits`, `ECALHits`, `LCALHits`, `SCALHits`, `HCALHits`, `MUONHits`) + passive support & `1.5 T` solenoid (`ALEPH_Support`).
- [`display/aleph.toml`](display/aleph.toml) — Classic LEP poster Nodehammer 3D display style configuration (`$LEPACY_ALEPH_DISPLAY_STYLE`).
- [`tests/`](tests/) — Self-contained unit tests for `galeph2db` (no CVMFS required).
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).

## Quick Start: ADBSCONS → SQLite → DD4hep / `ddsim`

### 1. Build and activate LEPacy

```bash
cmake -S . -B build
cmake --build build -j
ctest --test-dir build --output-on-failure
source build/thislepacy.sh
```

### 2. Convert ALEPH ADBSCONS to LEPacy SQLite

List available `ADBR` historical epochs (1989–2000):

```bash
python3 -m galeph2db list-epochs \
  /cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf
```

Convert the **complete ALEPH detector** for **LEP2 final (`200000`)** or **LEP1 Z-pole (`199400`)**:

```bash
python3 -m galeph2db convert \
  /cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf \
  -o /tmp/aleph_2000.sqlite \
  --period 200000 \
  --validate
```

### 3. Verify geometry, magnetic field, and run `ddsim`

```bash
# 1. Standalone C++ DD4hep builder check & 1.5 T solenoid check
lepacy_dd4hep_check \
  --db /tmp/aleph_2000.sqlite \
  --experiment aleph \
  --tag aleph_200000 \
  --expect-bz 1.5

# 2. Compact XML validation via geoPluginRun
ALEPH_SQLITE_DB=/tmp/aleph_2000.sqlite \
geoPluginRun -input "$LEPACY_ALEPH_COMPACT" \
  -plugin DD4hep_DetectorCheck -geometry -structure

# 3. Full Geant4 simulation via ddsim (writes all 8 per-subdetector EDM4hep collections)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
ALEPH_SQLITE_DB=/tmp/aleph_2000.sqlite \
ddsim --compactFile "$LEPACY_ALEPH_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 20 --outputFile /tmp/aleph_sim.edm4hep.root
```

## 3D Display (Nodehammer)

```bash
python3 -m lepacy_display pack /tmp/aleph_2000.sqlite -o /tmp/aleph_2000.nhproj
nodehammer viewer open /tmp/aleph_2000.nhproj --angle-cut --cut-start 0 --cut-end 90
```

## Running Tests

```bash
PYTHONPATH=common/python:experiments/aleph/tools python3 -m unittest discover -s experiments/aleph/tests -v
```
