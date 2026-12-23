# DELPHI in DD4hep (`lepacy/experiments/delphi`)

Reviving the **DELPHI** (DEtector with Lepton, Photon and Hadron Identification) experiment at LEP in **DD4hep** from the authoritative DELPHI Detector Database (`/cvmfs/delphi.cern.ch`).

## Contents

- [`PLAN.md`](PLAN.md) — Phased architecture, measured database inventory, shape/material translation strategy, and validation roadmap.
- [`tools/cargo2db/`](tools/cargo2db/) — Pure-Python DELPHI CARGO ASCII (`.asc`) → canonical LEPacy SQLite geometry converter (verified against `ddapp600.car`).
- [`compact/DELPHI.xml`](compact/DELPHI.xml) — DD4hep compact XML description with 20 dedicated per-subdetector EDM4hep readouts + `1.23 T` solenoid (`DELPHI_Support`).
- [`display/delphi.toml`](display/delphi.toml) — Classic LEP poster Nodehammer 3D display style configuration (`$LEPACY_DELPHI_DISPLAY_STYLE`).
- [`tests/`](tests/) — Self-contained unit tests and CARGO fixtures for `cargo2db`.
- [`tasks/`](tasks/) — Per-PR provenance artifacts (prompt & conversation, model used, tokens used, locally run software).

## Converting DELPHI CARGO ASCII to LEPacy SQLite

```bash
PYTHONPATH=common/python:experiments/delphi/tools python3 -m cargo2db convert \
  /cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/dat/cernsnap98a_nomlep.asc \
  /cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/dat/cernsnap99_nomlep.asc \
  -o /tmp/delphi_va0u.sqlite \
  --tag va0u_99 \
  --validate
```

Optional filters:
- `--vp YYYY-MM-DD` — evaluate the CARGO validity history at a specific date (handles DELPHI Y2K `100MMDD`/`101MMDD` dates and `.B`/`.C`/`.F`/`.W`/`.Z` updates).
- `--subsystems BEA,VD,TPC` — convert only selected top-level subsystems (transitively retaining `/DELF` and `*REPL` templates).

## 3D Display (Nodehammer)

```bash
source build/thislepacy.sh
python3 -m lepacy_display pack /tmp/delphi_va0u.sqlite -o /tmp/delphi_va0u.nhproj
nodehammer viewer open /tmp/delphi_va0u.nhproj --angle-cut --cut-start 0 --cut-end 90
```

## Running Tests

```bash
PYTHONPATH=common/python:experiments/delphi/tools python3 -m unittest discover -s experiments/delphi/tests -v
```
