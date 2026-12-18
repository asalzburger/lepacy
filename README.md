# LEPacy

**LEPacy** (*LEP + Legacy*) — reviving the LEP detectors (**A**LEPH, **D**ELPHI, **L**3, **O**PAL) in **DD4hep** and the modern Key4hep software ecosystem.

## Repository Layout

- `common/` — Shared canonical SQLite geometry schema (`common/schema/lepacy_db.sql`), Python API/validator (`lepacy_db`), and shared C++ DD4hep builder plugin (`common/dd4hep/`)
- `delphi/` — DELPHI detector revival (`delphi/tools/cargo2db`, `delphi/compact/DELPHI.xml`)
- `aleph/` — ALEPH detector revival
- `opal/` — OPAL detector revival
- `l3/` — L3 detector revival (planned)

## Quick Start (CMake + DD4hep Runtime)

From the repository root (with DD4hep / Key4hep / Spack environment active):

```bash
cmake -S . -B build -DCMAKE_INSTALL_PREFIX=$PWD/install
cmake --build build -j
ctest --test-dir build --output-on-failure
cmake --install build
```

Set up the runtime environment (DD4hep plugin `.components` paths, shared libraries, `PATH`, and `PYTHONPATH`) from either the build tree or install tree:

```bash
# From the build tree:
source build/thislepacy.sh

# Or from the installed prefix:
source install/bin/thislepacy.sh
```

Then convert and run DELPHI directly with DD4hep:

```bash
python3 -m cargo2db convert \
  /cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/dat/cernsnap98a_nomlep.asc \
  /cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/dat/cernsnap99_nomlep.asc \
  -o /tmp/delphi_va0u.sqlite --tag va0u_99 --validate

DELPHI_SQLITE_DB=/tmp/delphi_va0u.sqlite \
geoPluginRun -input "$LEPACY_DELPHI_COMPACT" \
  -plugin DD4hep_DetectorCheck -name DELPHI -geometry -structure
```

To build without DD4hep (Python tests only): `cmake -S . -B build -DLEPACY_BUILD_DD4HEP=OFF`.

## Workflow & Governance

All tasks follow a PR-driven workflow with per-PR provenance tracking (task prompt/conversation, model used, token usage, and locally run software):

- Contributor guidelines: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Agent rules & local environment notes: [`AGENTS.md`](AGENTS.md)
- Repository-wide task artifacts: [`docs/tasks/`](docs/tasks/)
