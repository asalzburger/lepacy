# LEPacy Common Infrastructure (`common/`)

Shared canonical geometry database schema, Python API/validator, and shared C++ **DD4hep** geometry/field builder used across all LEP detectors (**ALEPH**, **DELPHI**, **L3**, **OPAL**).

## Architecture

```text
  experiments/delphi/tools/cargo2db  ──┐                                       ┌──► common/dd4hep/ (DD4hep/Geant4)
  experiments/aleph/tools/galeph2db  ──┼──► <detector>.sqlite (common/schema) ─┤
  experiments/opal/tools/gopal2db    ──┤                                       └──► common/display/ (Nodehammer 3D)
  experiments/l3/tools/l3geo2db      ──┘
```

Each experiment's parser normalizes legacy formats (CARGO/DDAPP, GEANT3 `INIT`/BOS/DAF) into one canonical SQLite representation so downstream DD4hep, Geant4, ACTS, and validation modules are written once and shared across all four LEP detectors.

## Canonical Conventions

| Quantity | Unit / Format |
| :--- | :--- |
| Length | millimeters (`mm`) |
| Angle | radians (`rad`) |
| Density | `g/cm³` |
| Atomic weight | `g/mol` |
| Magnetic field | Tesla (`T`) |
| Timestamps | ISO-8601 UTC strings (e.g. `1998-04-01T00:00:00Z`) |

### Rigid Transforms
Every placement, boolean solid offset, and alignment stores an active local-to-parent rigid transform:

$$\mathbf{x}_{\text{parent}} = R \, \mathbf{x}_{\text{child}} + \mathbf{t}$$

where $R$ is an orthogonal $3 \times 3$ matrix ($R^T R = I$). Both DELPHI `REFR` ($Z$–$X'$–$Z'$ Euler angles) and GEANT3 `GSROTM` (6 spherical direction angles) are normalized to $R$ at ingestion time via `Transform3D`.

### Canonical Solid Types (`solids.shape_type`)
- `assembly` (`{}`)
- `box` (`dx`, `dy`, `dz` half-lengths)
- `tube` (`rmin`, `rmax`, `dz`, `phi_start`, `phi_delta`)
- `cone` (`dz`, `rmin1`, `rmax1`, `rmin2`, `rmax2`, `phi_start`, `phi_delta`)
- `polycone` (`phi_start`, `phi_delta`, `z[]`, `rmin[]`, `rmax[]`)
- `polyhedra` (`phi_start`, `phi_delta`, `num_sides`, `z[]`, `rmin[]`, `rmax[]`)
- `trd` (`dx1`, `dx2`, `dy1`, `dy2`, `dz`)
- `trap` (`dz`, `theta`, `phi`, `h1`, `bl1`, `tl1`, `alpha1`, `h2`, `bl2`, `tl2`, `alpha2`)
- `arb8` (`dz`, `vertices`: 8 `[x, y]` pairs — 4 at `-dz`, 4 at `+dz`)
- `sphere` (`rmin`, `rmax`, `theta_start`, `theta_delta`, `phi_start`, `phi_delta`)
- `paraboloid` (`rlo`, `rhi`, `dz`)
- `eltube` (`dx`, `dy`, `dz`)
- `hype` (`rmin`, `rmax`, `stereo_in`, `stereo_out`, `dz`)
- `cut_tube` (`rmin`, `rmax`, `dz`, `phi_start`, `phi_delta`, `n_low[3]`, `n_high[3]`)
- `tessellated` (`vertices[[x,y,z], ...]`, `facets[[i0,i1,i2,...], ...]`)
- `boolean` (`{}` + corresponding row in `boolean_ops`)

### Placement Modes (`placements.mode`)
- `both` (default): active in both `raw` and `clean` geometry modes.
- `raw`: exact historical DB placement (superseded in `clean` mode if a de-overlapped replacement exists).
- `clean`: documented micro-adjusted placement for overlap-free Geant4/ACTS tracking.

## Quick Usage (Python)

```bash
PYTHONPATH=common/python python3 -m lepacy_db summary path/to/detector.sqlite
PYTHONPATH=common/python python3 -m lepacy_db validate path/to/detector.sqlite
PYTHONPATH=common/python python3 -m lepacy_db dump-json path/to/detector.sqlite --epoch va0u --subsystem "BEA*"

# Convert SQLite geometry into Nodehammer 3D scenes (.nhb.zst) or styled projects (.nhproj):
PYTHONPATH=common/python python3 -m lepacy_display pack path/to/detector.sqlite -o /tmp/detector.nhproj
```

Run tests (zero external dependencies via stdlib `unittest`, or `pytest`):
```bash
PYTHONPATH=common/python python3 -m unittest discover -s common/tests -v
```

## Shared C++ DD4hep Builder (`common/dd4hep/`)

`common/dd4hep/` provides a detector-agnostic C++17 library (`libLepacyDD4hepCore`) and DD4hep compact XML plugin (`LepacySQLiteDetector` in `libLepacyDD4hep`) that reads any LEPacy canonical SQLite database directly into DD4hep/TGeo/Geant4.

### Performance & Volume Reuse Design
- **Single-pass bulk SQLite load** using prepared statements (7 flat queries per epoch, zero N+1 queries; read-only `mmap`).
- **Structural Solid deduplication** (`deduplicate_solids="true"`): identical primitives and boolean trees share one `dd4hep::Solid` (`TGeoShape`).
- **Bottom-up structural Volume deduplication** (`deduplicate_volumes="true"`): identical leaves and identical sub-assemblies (same solid, material, sensitivity, and placed children) are constructed **once** as a single `dd4hep::Volume` (`TGeoVolume` / `G4LogicalVolume`) and placed repeatedly — minimizing memory footprint and maximizing Geant4/TGeo voxelization & navigation cache locality.
- **Fast placement matrix dispatch**: identity transforms use `TGeoIdentity` (zero matrix allocation); pure translations use `TGeoTranslation`; pure rotations use `Rotation3D`; only general rigid transforms allocate a full `Transform3D`.
- **Lazy material instantiation**: only materials actually referenced by the selected subsystems are created in `TGeoManager`.

### Build & Run (with DD4hep installed, e.g. Spack / Key4hep)

```bash
cmake -S common/dd4hep -B /tmp/lepacy_dd4hep_build
cmake --build /tmp/lepacy_dd4hep_build -j 8

# Standalone verification & deduplication benchmark:
/tmp/lepacy_dd4hep_build/lepacy_dd4hep_check \
  --db /tmp/delphi_va0u.sqlite --experiment delphi --tag va0u_99 --expect-bz 1.23

# Via DD4hep compact XML + geoPluginRun:
DYLD_LIBRARY_PATH=/tmp/lepacy_dd4hep_build:$DYLD_LIBRARY_PATH \
DELPHI_SQLITE_DB=/tmp/delphi_va0u.sqlite \
geoPluginRun -input experiments/delphi/compact/DELPHI.xml \
  -plugin DD4hep_DetectorCheck -name DELPHI -geometry -structure
```

## Shared Nodehammer Display Tooling (`common/display/` & `common/python/lepacy_display/`)

See [`display/README.md`](display/README.md) for building `extern/nodehammer` and generating styled `.nhb.zst` / `.nhproj` 3D detector displays from any LEPacy SQLite database.
