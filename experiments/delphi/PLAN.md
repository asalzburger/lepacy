# DELPHI → DD4hep Conversion Plan

> **Status:** Draft for review and sign-off (`delphi-planning`). Implementation PRs will start after sign-off.

## 1. Objective

Build a faithful, modular, and verifiable **DD4hep** description of the **DELPHI** detector directly from the authoritative DELPHI Detector Database (CARGO / DDAPP) preserved on `/cvmfs/delphi.cern.ch`, enabling:

- Geant4 simulation (`ddsim` / Key4hep),
- Modern track reconstruction testbeds (e.g., ACTS `DD4hepDetector`),
- Multi-epoch LEP1 (Z-pole) and LEP2 geometry configurations, and
- Quantitative validation against original DELPHI DDAPP navigation and published material budgets.

---

## 2. Authoritative Source Material (Verified on `/cvmfs/delphi.cern.ch`)

| Resource | Path on `/cvmfs/delphi.cern.ch` | Role |
| :--- | :--- | :--- |
| **Frozen CARGO ASCII snapshots** | `releases/darwin-15-arm64/v16082025/simana/<ver>/dat/cernsnap*.asc` | Immediately parseable plain-text `*MATC` (materials) and `*GEOM` (geometry) records for each LEP1/LEP2 release (`v91f`–`va0u`). |
| **Complete CARGO schema** | `releases/darwin-15-arm64/v16082025/simana/va0u/dat/export_v.sysf500` | Self-documenting definitions of all `GEOM`, `SDVG`, and `MATC` fields and all 13 shape codes. |
| **Full historical binary DB** | `condition-data/DBgeom.dat` (32 MB), `DBsysf.dat`, `DBcalb.dat` | Complete time-dependent geometry, alignment, and sensing-device history across all LEP runs. |
| **Native macOS ARM64 DB tools** | `releases/darwin-15-arm64/latest/bin/{dtobcd,dlist,dplot}` | Prebuilt Apple Silicon binaries to export any validity-point snapshot (`SNA, T=GEOM, VP=YYMMDD`) to ASCII. |
| **DDAPP & CARGO manuals** | `docs/ddb/ddapp600.pdf`, `docs/ddb/cargo600.pdf` | Reference specs for hierarchy, `REFR`/`MTRX` transforms, `COMG` booleans, `DUMY` envelopes, and `REPL` replications. |
| **Ground-truth Fortran source** | `releases/darwin-15-arm64/v16082025/ddb/src/car/ddapp600.car` | Exact mathematical definitions of every shape primitive, Euler angle convention, and replication rule. |

---

## 3. Measured Database Inventory (`cernsnap98a_nomlep.asc` Baseline)

A programmatic scan of the LEP2 baseline snapshot (`simana/va0u/dat/cernsnap98a_nomlep.asc`, 6.8 MB / 148,624 lines) yields:

- **Materials (`*MATC`):** **229** entries (all defined via `MATF`: density, $Z$, $A$, $X_0$, $\lambda_I$; 0 `CONS`/`FRAC` mixtures in this snapshot, though mixture support will be included for completeness).
- **Geometry (`*GEOM`):** **8,672** `DETG` volume records + **128** `SDVG` sensing-device records across **50** top-level modules under `/DELF`.
- **Hierarchy depth:** max depth **6** (`depth 1: 50`, `2: 1,099`, `3: 1,341`, `4: 4,330`, `5: 566`, `6: 1,286`).
- **Placements:** **5,084** `*REFR` records (shifts + Z–X'–Z' Euler angles) and **1,165** `*MTRX` records (explicit 3×4 rotation+translation matrices).
- **Replications (`*REPL`):** **1,915** records (including full mirrored endcaps/sectors such as `FCB2`, `HAF1/2`, `MUF2`–`4`, `HOF1`).
- **Boolean solids (`*COMG`):** **108** expressions (`+`, `-`, `*` combining `SHAP` + `SHA1`–`SHA9` with `REF1`–`REF9`).

### Shape Primitives & Target DD4hep / TGeo Mapping

| DELPHI `SHAP` | Primary Count | Extra (`SHA1`–`9`) | Meaning (`export_v.sysf500`) | Target DD4hep / TGeo Solid | Notes / Verification Needed |
| :--- | ---: | ---: | :--- | :--- | :--- |
| `BRIK` | 2,754 | 101 | Centered box (full X, Y, Z) | `dd4hep::Box` (`TGeoBBox`) | Halve dimensions; cm → DD4hep units. |
| `PL04` | 1,017 | 2 | Arbitrary 8-corner hexahedron | `dd4hep::EightPointSolid` (`TGeoArb8`) or `TGeoTessellated` | Verify corner ordering & face planarity in `ddapp600.car`. |
| `DUMY` | 729 | 0 | Non-geometric grouping envelope | `dd4hep::Assembly` (`TGeoVolumeAssembly`) | Propagates transforms; no own material/hole. |
| `CYL1` | 713 | 63 | Cylindrical tube/sector | `dd4hep::Tube` (`TGeoTubeSeg`) | Shift $z$ center to $(z_{\min}+z_{\max})/2$; check $\Delta\phi$. |
| `FORB` | 549 | 9 | 4-sided box/trapezoid w/ parallel sides | `dd4hep::Trap` / `TGeoArb8` | Verify azimuth, side angle, & sloped $z_{\min}/z_{\max}$ in `ddapp600.car`. |
| `PARA` | 288 | 0 | Paraboloid shell (`RIB*` mirrors only) | `dd4hep::Paraboloid` / tessellated shell | Check focus, polar axis $(\theta,\phi)$, and $(\theta,\phi)$ bounds. |
| `POL4` | 261 | 21 | $N$-unit polygonal prism (4-sided unit) | `dd4hep::PolyhedraRegular` / $N \times$ placed `FORB` | Check whether sloped $z$ edges require $N$ placed `Arb8`s vs `Pgon`. |
| `CYL3` | 214 | 14 | Conical frustum/sector | `dd4hep::ConeSegment` (`TGeoConeSeg`) | Shift $z$ center; map $(r_{\min}, r_{\max})$ at $z_{\min}, z_{\max}$. |
| `SPHE` | 120 | 0 | Spherical shell (`RIF1`/`RIF2` mirrors) | `dd4hep::Sphere` (`TGeoSphere`) | Apply center offset $(x_c, y_c, z_c)$ in placement. |
| `CYL2` | 87 | 0 | Trapezoid rotated about Z (sloped $z(r)$) | `dd4hep::Polycone` (`TGeoPcon`) | Exact 3–4 $z$-plane polycone (or boolean cone difference). |
| `PL44` | 48 | 0 | Union of two `PL04` (`EMF1`/`EMF2`) | `dd4hep::UnionSolid` of 2 `PL04` | Verify shared corner indexing (12 corners = 37 words). |
| `POL6` | 38 | 12 | $N$-unit polygonal prism (6-sided unit) | `TGeoPgon` / `dd4hep::ExtrudedPolygon` | Used in `TPC*` (36) and `HPS*` (2). |
| `PL34` | 5 | 0 | Union of `PL04` + `PL03` (`MUF1`, `MUS*`) | `dd4hep::UnionSolid` (`PL04` + 6-corner wedge) | Verify 10-corner indexing (31 words) in `ddapp600.car`. |

### Top-Level Modules by Subsystem (50 Modules under `/DELF`)

- **Beam Pipe & IR:** `BEA*` (104), `SCQ1`–`2` (2)
- **Tracking:** `VD**` (2,115), `ID**` (136), `TPC*` (81), `OD**` (71), `FCA1`–`2` (80), `FCB1`–`2` (179)
- **PID & Timing:** `RIB*` (987), `RIF1`–`2` (566), `TOF*` (127), `HOF1`–`2` (62)
- **EM Calorimetry & Luminosity:** `HPC*` (413), `HPS*` (290), `EMF1`–`2` (150), `STC*` (132), `LUM1`–`4` (176), `TAG1`–`2`,`TAG9` (137)
- **Hadron Calorimetry:** `HAB*` (1,417), `HAF1`–`4` (251)
- **Solenoid & Muon System:** `COI*` (137), `MUB1`–`3` (615), `MUF1`–`4` (38), `MUS*` (369)
- **Services & Infrastructure:** `CAB1`–`2` (26), `BLK1`–`2` (2), `PLAT` (5), `LAS*` (3)

---

## 4. Proposed Architecture

We propose a **two-stage, data-driven pipeline** rather than hand-coding 8,672 volumes in XML or C++:

1. **Stage A — CARGO Parser & Normalized IR (`experiments/delphi/tools/cargo2ir/`)**
   - Pure Python (no Fortran build required to parse `.asc` snapshots; optional wrapper around `dtobcd` for arbitrary `VP=YYMMDD` dumps from `DBgeom.dat`).
   - Parses `*MATC` and `*GEOM` (including `.B`, `.C`, `.F`, `.W`, `.Z` update semantics when merging year-specific files like `cernsnap99_nomlep.asc` + `cernsnap2001_vd2000.asc`).
   - Resolves short and long `*REPL` references while preserving volume-template sharing (avoiding unnecessary geometry duplication in TGeo/Geant4).
   - Validates every record against `export_v.sysf500` and writes a clean, versioned JSON/YAML IR + DD4hep material XML.
2. **Stage B — DD4hep C++ Detector Plugin & Compact XML (`experiments/delphi/src/`, `experiments/delphi/compact/`)**
   - Built with CMake against `dd4hep@1.38` (tested locally in the macOS ARM64 Spack environment and via Key4hep CI).
   - Top-level `experiments/delphi/compact/DELPHI.xml` defines global constants, magnetic field (`1.23 T` solenoid), material table, readouts, and per-subsystem `<include>` toggles so any subset (e.g., `BEA*` + `VD**` + `TPC*`) can be loaded standalone.
   - C++ `DD4hep` detector constructor consumes the normalized IR, builds TGeo/DD4hep solids for all 13 primitives + `COMG` booleans + `DUMY` assemblies, attaches sensitive-detector hooks & `BitField64` readouts for active elements (`SDVG` / sensing layers), and supports optional `raw` vs `clean` (micro-de-overlapped) placement modes.

---

## 5. Phased Implementation Roadmap

Each phase below corresponds to a dedicated `<detector>-<task>` PR (with its own provenance artifact at `experiments/delphi/tasks/pr<N>-<task>.md`):

| Phase | Branch / PR | Scope & Deliverables | Exit / Verification Criteria |
| :---: | :--- | :--- | :--- |
| **0** | `delphi-planning` *(this PR)* | Measure DB inventory, define architecture, shape mappings, and milestones. | Signed off by reviewer. |
| **1** | `delphi-scaffold` | `experiments/delphi/CMakeLists.txt`, minimal `DELPHI.xml` world envelope, headless validation scripts (`checkGeometry`, `checkOverlaps`, `materialScan`, `geoConverter`, `actsvg` 2D SVG views). | Builds cleanly against local Spack `dd4hep@1.38`; `checkGeometry` passes. |
| **2** | `delphi-cargo-parser` | Python CARGO ASCII parser, `.C`/`.F`/`.W`/`.Z` update merger, `*REPL` resolver, schema validator, IR exporter, and unit tests on small fixtures. | 100% of `cernsnap98a_nomlep.asc` + `2000` updates parse with zero unresolved `REPL`s or unknown fields. |
| **3** | `delphi-materials-shapes` | DD4hep material builder (all 229 `*MATC`) + C++ factory for `BRIK`, `CYL1`, `CYL2`, `CYL3`, `DUMY`, `REFR`/`MTRX`, and `COMG` booleans. | Unit tests verify exact dimensions, volumes, Euler rotation signs, and point-in-solid queries against `ddapp600.car`. |
| **4** | `delphi-beampipe` | **First vertical slice:** Beam pipe (`BEA*`, 104 records) + `SCQ1`/`SCQ2`. | Zero TGeo overlaps; $r$–$z$ `actsvg` drawing and `materialScan` ($X_0$) match DELPHI beam-pipe specs. |
| **5** | `delphi-tracker` | Inner tracking system: `VD**` (with 2000 alignment/updates), `ID**`, `TPC*` (+ `POL6`), `OD**` (+ `FORB`, `POL4`), `FCA1`–`2`, `FCB1`–`2`; sensitive detectors & readouts. | Zero fatal overlaps; $X/X_0(\theta)$ tracking material budget cross-checked against DELPHI NIM; ready for ACTS `DD4hepDetector` smoke test. |
| **6** | `delphi-pid-calorimeters` | `RIB*`/`RIF1`–`2` (+ `PL04`, `PARA`, `SPHE`), `HPC*`/`HPS*`, `EMF1`–`2` (+ `PL44`), `TOF*`/`HOF1`–`2`, `STC*`/`LUM1`–`4`/`TAG*`, `HAB*`/`HAF1`–`4`. | All calorimeter & RICH modules load cleanly; `geoConverter` → ROOT/GDML/OBJ succeeds; radiation/interaction length scans validated. |
| **7** | `delphi-magnet-muons` | Solenoid coil (`COI*`), muon chambers (`MUB1`–`3`, `MUF1`–`4`, `MUS*` + `PL34`), services (`CAB*`, `BLK*`, `PLAT`, `LAS*`), and solenoid field (`1.23 T`). | Full 50-module DELPHI loads cleanly in DD4hep and Geant4 (`ddsim` single-muon/geonantino test). |
| **8** | `delphi-validation` | Ray-tracing cross-check comparing DD4hep/TGeo navigator vs native macOS DDAPP (`DPOINT`/`DPDIST`), multi-year LEP1 (`v94c` 1994 Z-pole) vs LEP2 (`va0u` 2000) snapshots, and Key4hep container CI. | Quantitative agreement report (material budget, boundary distances, overlap report) committed under `experiments/delphi/`. |

---

## 6. Technical Risks & Decisions Needed for Sign-Off

1. **Primary baseline epoch:** Confirm starting with **LEP2 (`va0u`, 1998–2000)** as the primary target (with `v94c` 1994 LEP1 Z-pole added via the same parser in Phase 8), or whether you prefer **LEP1 1994 (`v94c`)** first.
2. **Euler angle & corner-ordering fidelity:** `REFR` uses Z–X'–Z' Euler angles and `MTRX` uses 3×4 matrices; exact active/passive conventions and `PL04`/`FORB`/`POL4`/`POL6` formulas must be verified directly against `ddapp600.car` (and tested numerically against native DDAPP `DPOINT` on macOS).
3. **Historical overlaps:** DDAPP used binary-search decision trees and tolerated some touching/slightly overlapping volumes that Geant4/TGeo flags. Proposal: support a `raw` mode (exact database numbers) and a `clean` mode (explicit, documented tolerance/clearance rules for Geant4/ACTS).
4. **Local Geant4 physics data:** The local macOS Spack `geant4@11.4.3` is built with `~data` (geometry/overlap/material tools work immediately; geantino and physics `ddsim` runs will need `GEANT4_DATA_DIR` or Key4hep CI).
5. **Tracking priority:** Confirm whether prioritizing **`delphi-beampipe` → `delphi-tracker`** (`VD**`, `ID**`, `TPC*`, `OD**`, `FCA`/`FCB`) ahead of calorimeters/RICH aligns with your intended ACTS / reconstruction milestones.
