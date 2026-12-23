# LEPacy

**LEPacy** (*LEP + Legacy*) — reviving the LEP detectors (**A**LEPH, **D**ELPHI, **L**3, **O**PAL) in **DD4hep** and the modern Key4hep software ecosystem via a shared canonical SQLite geometry database.

- **Web Console (GitHub Pages):** [asalzburger.github.io/lepacy](https://asalzburger.github.io/lepacy/) — late-1980s style 4-panel LEP event display console (`docs/site/`)

```text
  experiments/delphi/tools/cargo2db  ──┐                                       ┌──► common/dd4hep/ (DD4hep/Geant4)
  experiments/aleph/tools/galeph2db  ──┼──► <detector>.sqlite (common/schema) ─┤
  experiments/opal/tools/gopal2db    ──┤                                       └──► common/display/ + extern/nodehammer (3D displays)
  experiments/l3/tools/l3geo2db      ──┘
```

## Repository Layout

- `common/` — Shared canonical SQLite geometry schema (`common/schema/lepacy_db.sql`), zero-dependency Python APIs (`lepacy_db`, `lepacy_display`), Nodehammer display helpers (`common/display/`), and shared C++17 DD4hep builder plugin (`common/dd4hep/`)
- `experiments/` — Detector revivals, compact XMLs, converters, unit tests, and Nodehammer display styles:
  - `experiments/aleph/` — ALEPH (`tools/galeph2db`, `compact/ALEPH.xml`, `display/aleph.toml`, `tests/`)
  - `experiments/delphi/` — DELPHI (`tools/cargo2db`, `compact/DELPHI.xml`, `display/delphi.toml`, `tests/`)
  - `experiments/l3/` — L3 (`tools/l3geo2db`, `compact/L3.xml`, `display/l3.toml`, `tests/`)
  - `experiments/opal/` — OPAL (`tools/gopal2db`, `compact/OPAL.xml`, `display/opal.toml`, `tests/`)
- `validation/` — Field-free (`B = 0`) Geant3 vs Geant4 material-budget and hit-position validation campaign (`validation/PLAN.md`)
- `extern/` — External git submodules:
  - `extern/nodehammer/` — Upstream [`paulgessinger/nodehammer`](https://github.com/paulgessinger/nodehammer) 3D detector geometry viewer (`main`)

---

## Getting Started Recipe

### Prerequisites
- **C++ / DD4hep stack:** CMake ≥ 3.18, C++17 compiler, DD4hep (`DDCore`), ROOT (`TGeo`), SQLite3, `nlohmann_json`, Python ≥ 3.11 (e.g. Key4hep on Linux or a Spack DD4hep environment on macOS).
- **Optional (for interactive 3D displays):** Conan + C++23 compiler + `just` to build `extern/nodehammer` (see [`common/display/README.md`](common/display/README.md)).
- **Optional (for full real DELPHI geometry):** `/cvmfs/delphi.cern.ch` mounted. Without CVMFS, all unit tests and DD4hep smoke tests still run out-of-the-box using the bundled fixtures in `experiments/delphi/tests/fixtures/`.

### 1. Clone and activate your DD4hep environment

```bash
git clone --recurse-submodules git@github.com:asalzburger/lepacy.git
cd lepacy

# If already cloned without submodules:
# git submodule update --init --recursive

# Example A: Key4hep on Linux (CVMFS)
source /cvmfs/sw.hsf.org/key4hep/setup.sh

# Example B: Spack DD4hep environment on macOS
# source /path/to/spack/share/spack/setup-env.sh
# spack env activate /path/to/dd4hep-env
```

### 2. Configure, build, test, and install

```bash
cmake -S . -B build -DCMAKE_INSTALL_PREFIX="$PWD/install"
cmake --build build -j
ctest --test-dir build --output-on-failure
cmake --install build
```

> **Without DD4hep (Python tools & tests only):**
> ```bash
> cmake -S . -B build -DLEPACY_BUILD_DD4HEP=OFF
> ctest --test-dir build --output-on-failure
> ```

### 3. Activate the LEPacy DD4hep runtime

Source `thislepacy.sh` (works in both `bash` and `zsh`) from either the build tree or the installed prefix. It sets `LEPACY_ROOT`, `LEPACY_COMPACT_DIR`, `LEPACY_EXPERIMENTS_DIR`, `LEPACY_{DELPHI,ALEPH,OPAL,L3}_COMPACT`, `LEPACY_{DELPHI,ALEPH,OPAL,L3}_DISPLAY_STYLE`, `NODEHAMMER_BIN` (when `extern/nodehammer` is built), `PATH`, `PYTHONPATH`, `ROOT_INCLUDE_PATH`, `CMAKE_PREFIX_PATH`, and preserves `DD4hepINSTALL` alongside LEPacy's plugin `.components` directory in `DD4HEP_LIBRARY_PATH`, `DYLD_LIBRARY_PATH` (macOS), and `LD_LIBRARY_PATH` (Linux):

```bash
# From the build tree:
source build/thislepacy.sh

# Or from the installed prefix (works even in a fresh shell):
source install/bin/thislepacy.sh
```

### 4. Convert DELPHI CARGO ASCII into a canonical LEPacy SQLite DB

**Option A — Full real DELPHI `va0u` detector (requires `/cvmfs/delphi.cern.ch`):**

```bash
python3 -m cargo2db convert \
  /cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/dat/cernsnap98a_nomlep.asc \
  /cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/simana/va0u/dat/cernsnap99_nomlep.asc \
  -o /tmp/delphi_va0u.sqlite \
  --tag va0u_99 \
  --validate
```

**Option B — Offline mini fixture (no CVMFS required):**

```bash
python3 -m cargo2db convert \
  experiments/delphi/tests/fixtures/mini_delphi.asc \
  experiments/delphi/tests/fixtures/mini_delphi_update.asc \
  -o /tmp/delphi_va0u.sqlite \
  --tag va0u_99 \
  --validate
```

Inspect or validate any generated SQLite DB at any time:

```bash
python3 -m lepacy_db summary /tmp/delphi_va0u.sqlite
python3 -m lepacy_db validate /tmp/delphi_va0u.sqlite
```

### 5. Load and inspect DELPHI in DD4hep

```bash
# 1. Standalone C++ DD4hep builder check, volume-deduplication stats & 1.23 T solenoid check
lepacy_dd4hep_check \
  --db /tmp/delphi_va0u.sqlite \
  --experiment delphi \
  --tag va0u_99 \
  --expect-bz 1.23

# Optional: inspect a single subsystem subset (e.g. beam pipe + vertex detector) or export ROOT TGeo:
lepacy_dd4hep_check \
  --db /tmp/delphi_va0u.sqlite \
  --experiment delphi \
  --tag va0u_99 \
  --subsystems BEA,VD \
  --export-root /tmp/delphi_vd.root

# 2. Standard DD4hep compact XML check via geoPluginRun
DELPHI_SQLITE_DB=/tmp/delphi_va0u.sqlite \
geoPluginRun -input "$LEPACY_DELPHI_COMPACT" \
  -plugin DD4hep_DetectorCheck -name DELPHI -geometry -structure

# 3. Radial barrel material scan (0 -> 5.5 m along +x)
DELPHI_SQLITE_DB=/tmp/delphi_va0u.sqlite \
materialScan "$LEPACY_DELPHI_COMPACT" 0 0 0 5500 0 0

# 4. Run full Geant4 simulation via ddsim (writes EDM4hep output)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
DELPHI_SQLITE_DB=/tmp/delphi_va0u.sqlite \
ddsim --compactFile "$LEPACY_DELPHI_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 10 --outputFile /tmp/delphi_sim.edm4hep.root
```

### 6. Convert and simulate ALEPH (LEP1 `199400` / LEP2 `200000`)

```bash
# 1. Convert full ALEPH ADBSCONS geometry (requires /cvmfs/aleph.cern.ch)
python3 -m galeph2db convert \
  /cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf \
  -o /tmp/aleph_2000.sqlite \
  --period 200000 \
  --validate

# 2. Verify DD4hep geometry & 1.5 T solenoid
lepacy_dd4hep_check \
  --db /tmp/aleph_2000.sqlite \
  --experiment aleph \
  --tag aleph_200000 \
  --expect-bz 1.5

# 3. Validate compact XML via geoPluginRun
ALEPH_SQLITE_DB=/tmp/aleph_2000.sqlite \
geoPluginRun -input "$LEPACY_ALEPH_COMPACT" \
  -plugin DD4hep_DetectorCheck -geometry -structure

# 4. Run full Geant4 simulation via ddsim (8 per-subdetector EDM4hep hit collections)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
ALEPH_SQLITE_DB=/tmp/aleph_2000.sqlite \
ddsim --compactFile "$LEPACY_ALEPH_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 20 --outputFile /tmp/aleph_sim.edm4hep.root
```

### 7. Convert and simulate OPAL (LEP1 `fullg134.fzinit` / LEP2 `fullg142.fxinit`)

```bash
# 1. Convert full OPAL ZEBRA FZ geometry (requires /cvmfs/opal.cern.ch)
python3 -m gopal2db convert \
  /cvmfs/opal.cern.ch/db/fullg142.fxinit \
  -o /tmp/opal_fullg142.sqlite \
  --validate

# 2. Verify DD4hep geometry & 0.435 T warm solenoid
lepacy_dd4hep_check \
  --db /tmp/opal_fullg142.sqlite \
  --experiment opal \
  --tag opal_fullg142 \
  --expect-bz 0.435

# 3. Validate compact XML via geoPluginRun
OPAL_SQLITE_DB=/tmp/opal_fullg142.sqlite \
geoPluginRun -input "$LEPACY_OPAL_COMPACT" \
  -plugin DD4hep_DetectorCheck -geometry -structure

# 4. Run full Geant4 simulation via ddsim (17 per-subdetector EDM4hep hit collections)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
OPAL_SQLITE_DB=/tmp/opal_fullg142.sqlite \
ddsim --compactFile "$LEPACY_OPAL_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 20 --outputFile /tmp/opal_sim.edm4hep.root
```

### 8. Convert and simulate L3 (CERN EOS DBL3/RZ `db/99` or offline `--mode parametric`)

```bash
# 1. Build L3 1999 LEP2 geometry from CERN EOS DBL3/ZEBRA RZ (or use --mode parametric --epoch lep2 offline)
python3 -m l3geo2db build \
  --dbl3-dir /Users/salzburg/eos/experiment/l3/castor2015/db/99 \
  -o /tmp/l3_1999.sqlite \
  --validate

# 2. Verify DD4hep geometry, 0.50 T solenoid, and 0 overlaps
lepacy_dd4hep_check \
  --db /tmp/l3_1999.sqlite \
  --experiment l3 \
  --tag l3_1999 \
  --expect-bz 0.5 \
  --check-overlaps

# 3. Validate compact XML via geoPluginRun
L3_SQLITE_DB=/tmp/l3_1999.sqlite \
geoPluginRun -input "$LEPACY_L3_COMPACT" \
  -plugin DD4hep_DetectorCheck -geometry -structure

# 4. Run full Geant4 simulation via ddsim (11 per-subdetector EDM4hep hit collections)
# Note: on macOS with SIP, invoke via `python3 "$(which ddsim)"` so DYLD_LIBRARY_PATH is preserved.
L3_SQLITE_DB=/tmp/l3_1999.sqlite \
ddsim --compactFile "$LEPACY_L3_COMPACT" \
  --enableGun --gun.particle mu- --gun.energy "45*GeV" --gun.distribution uniform \
  --numberOfEvents 20 --outputFile /tmp/l3_sim.edm4hep.root
```

### 9. Interactive 3D Detector Displays with Nodehammer (`extern/nodehammer`)

Every experiment ships a classic LEP poster style under `experiments/<exp>/display/<exp>.toml`, paired with the shared `lepacy_display` converter (`common/python/lepacy_display/` + `common/display/README.md`) and the `extern/nodehammer` submodule:

```bash
# 1. Build extern/nodehammer once (requires Conan + C++23 + just)
(cd extern/nodehammer && just deps && just configure && just build-nodehammer)

# 2. Re-source thislepacy.sh so nodehammer and style variables are on PATH/env
source build/thislepacy.sh

# 3. Convert any LEPacy SQLite DB and pack a styled .nhproj archive
python3 -m lepacy_display pack /tmp/delphi_va0u.sqlite -o /tmp/delphi.nhproj

# 4. Open interactively with a 90-degree cutaway (or drop the .nhproj into the web viewer)
nodehammer viewer open /tmp/delphi.nhproj --angle-cut --cut-start 0 --cut-end 90
```

See [`common/display/README.md`](common/display/README.md) for all four palettes and advanced CLI options.

---

## Workflow & Governance

All tasks follow a PR-driven workflow with per-PR provenance tracking (task prompt/conversation, model used, token usage, and locally run software):

- Contributor guidelines: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Agent rules & local environment notes: [`AGENTS.md`](AGENTS.md)
- Repository-wide task artifacts: [`docs/tasks/`](docs/tasks/)
