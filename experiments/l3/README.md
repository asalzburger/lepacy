# L3 in DD4hep (`lepacy/experiments/l3`)

Reviving the **L3** experiment at CERN's LEP collider in **DD4hep** / **Geant4 (`ddsim`)** via a **Hybrid DBL3/RZ + NIM A** pipeline that reads the real CERN EOS L3 **DBL3 / CERNLIB ZEBRA RZ** geometry and optical survey databases (`/eos/experiment/l3/castor2015/db/{90..99,00}/`) alongside the L3 construction & LEP2 upgrade engineering papers (*NIM A 289 (1990)*, *A 351 (1994)*, *A 381 (1996)*, *A 383 (1996)*, *A 406 (1998)*) into the shared LEPacy SQLite → DD4hep architecture (`common/`).

## Contents

- [`PLAN.md`](PLAN.md) — Verified CERN EOS DBL3/ZEBRA RZ database inventory, hybrid DBL3 + NIM A architecture, 11-subdetector EDM4hep readout map, `0.5 T` magnet/support-tube layout, and phased roadmap.
- [`tools/l3geo2db/`](tools/l3geo2db/) — Pure-Python CERNLIB ZEBRA RZ Exchange-mode reader (`dbl3_rz.py`) + hybrid/parametric L3 geometry builder → canonical LEPacy SQLite converter (`materials.py`, `subdetectors.py`, `converter.py`, `cli.py`).
- [`compact/L3.xml`](compact/L3.xml) — DD4hep compact description with **11 dedicated per-subdetector EDM4hep readouts** (`SMDHits`, `TECHits`, `BGOHits`, `EGAPHits`, `SCNTHits`, `HCALHits`, `MUFTHits`, `MUBHits`, `MUFHits`, `LUMIHits`, `SLUMHits`) and `L3_Support` loading the uniform **`0.50 T`** solenoid enclosing the barrel muon spectrometer.
- [`display/l3.toml`](display/l3.toml) — Classic LEP poster Nodehammer 3D display style configuration (`$LEPACY_L3_DISPLAY_STYLE`).
- [`tests/`](tests/) — Self-contained unit tests (`test_l3geo2db.py`) verifying synthetic ZEBRA RZ binary reading, cross-record continuation banks, and full `lep2`/`lep1`/`1994` SQLite generation with zero EOS dependency.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).

## Quick Start (`l3geo2db` → DD4hep → `ddsim`)

```bash
source build/thislepacy.sh

# 1) Build from real CERN EOS DBL3/RZ databases (1999 LEP2 as-built)
python3 -m l3geo2db build \
  --dbl3-dir /Users/salzburg/eos/experiment/l3/castor2015/db/99 \
  -o /tmp/l3_1999.sqlite --validate

#    (Or build offline without EOS: --mode parametric --epoch lep2|1994|lep1)
python3 -m l3geo2db build --mode parametric --epoch lep2 \
  -o /tmp/l3_lep2.sqlite --validate

# 2) Verify DD4hep geometry, 0.50 T solenoid, and 0 overlaps
lepacy_dd4hep_check \
  --db /tmp/l3_1999.sqlite --experiment l3 --tag l3_1999 \
  --expect-bz 0.5 --check-overlaps

# 3) Validate compact XML via geoPluginRun
L3_SQLITE_DB=/tmp/l3_1999.sqlite \
geoPluginRun -input "$LEPACY_L3_COMPACT" \
  -plugin DD4hep_DetectorCheck -geometry -structure

# 4) Run full Geant4 simulation via ddsim (11 per-subdetector EDM4hep hit collections)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
L3_SQLITE_DB=/tmp/l3_1999.sqlite \
ddsim --compactFile "$LEPACY_L3_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 20 --outputFile /tmp/l3_sim.edm4hep.root
```

## 3D Display (Nodehammer)

```bash
python3 -m lepacy_display pack /tmp/l3_1999.sqlite -o /tmp/l3_1999.nhproj
nodehammer viewer open /tmp/l3_1999.nhproj --angle-cut --cut-start 0 --cut-end 90
```

## Running Tests

```bash
PYTHONPATH=common/python:experiments/l3/tools python3 -m unittest discover -s experiments/l3/tests -v
```
