# OPAL → DD4hep Revival Plan (`lepacy/opal`)

This document outlines the architecture, measured source inventory from `/cvmfs/opal.cern.ch`, GEANT3 ZEBRA FZ decoding strategy, subdetector & sensitive-readout mapping, and phased implementation plan to revive the **OPAL** (*Omni-Purpose Apparatus for LEP*) detector in **DD4hep** / **Geant4 (`ddsim`)** using the shared LEPacy canonical SQLite → DD4hep pipeline (`common/`).

---

## 1. Authoritative Source Inventory (`/cvmfs/opal.cern.ch`)

Unlike DELPHI (CARGO ASCII flat dumps) and ALEPH (ADBSCONS BOS DAF parameter tables + Fortran procedural geometry), OPAL preserves **both** the complete GOPAL GEANT3 Fortran source **and** the authoritative pre-instantiated GEANT3 ZEBRA `GSAVE('INIT')` binary geometry dumps across the entire LEP1–LEP2 history:

| Source | Path on `/cvmfs/opal.cern.ch` | Contents & Role |
|---|---|---|
| **ZEBRA FZ Exchange-mode geometry dumps** | `db/fullg142.fxinit` (`2.6 MB`), `db/fullg141.fxinit` (`2.6 MB`) | Final LEP2 (1999–2000) bit-exact instantiated GEANT3 `INIT` structures (`JVOLUM`, `JMATE`, `JTMED`, `JROTM`, `JSET`, `JPART`, `JRUNG`) in big-endian ZEBRA FZ Exchange format (`LREC = 8100` words, steering magic `0x0123CDEF 0x80708070`). |
| **ZEBRA FZ Native-mode historical dumps** | `db/fullg124.fzinit` .. `db/fullg141.fzinit` (16 files, `0.9–2.6 MB`) | Complete 1990–1999 LEP1 & LEP2 historical epochs (`fullg124` 1990, `fullg130` 1993 SI+SW, `fullg134` 1995 LEP1 final, `fullg136` 1996 LEP2 start, `fullg140` 1998 MIP plug, `fullg141` 1999) in big-endian Fortran unformatted sequential ZEBRA FZ Native format — same internal ZEBRA bank payload as `.fxinit`. |
| **GOPAL 1.44 Fortran geometry & field sources** | `pro/src/car/gopag144.car` (`1.4 MB`, `202` `OGEOM` decks + `GUFLDFUL`), `pro/src/car/gopal144.car` (`755 KB`) | Reference Fortran source verifying `V142 → V144` delta (only 1-line `FKLS` sensitivity change in `V143`; `V144` is a pure ROPE420 rename), magnetic field parameterization (`GUFLD` / `FLDFAC`), and subdetector naming/documentation. |

### Why Direct ZEBRA FZ Decoding Beats Manual Fortran Porting
1. **100% bit-exact fidelity to GOPAL:** Reading `JVOLUM`, `JMATE`, `JTMED`, `JROTM`, and `JSET` directly from `fullg*.fxinit` / `fullg*.fzinit` reproduces every single volume, `GSPOSP` parameterized placement, `GSDVN`/`GSDVT` division, material/mixture, rotation matrix, and sensitive volume registered by GOPAL — with **zero** risk of Fortran porting bugs across 202 `OGEOM` decks.
2. **All 17 historical LEP1 & LEP2 epochs for free:** Supporting both ZEBRA FZ Exchange (`.fxinit`) and Native (`.fzinit`) record framing in ~250 lines of zero-dependency Python unlocks every OPAL geometry from 1990 (`fullg124`) through 2000 (`fullg142`).
3. **Reusable across LEP:** The same pure-Python ZEBRA FZ GEANT3 geometry reader (`zebra_fz.py`) can also decode any other GEANT3 `GSAVE('INIT')` dump (e.g. if an L3 `sil3` ZEBRA dump is recovered).

---

## 2. Measured Geometry Inventory (`fullg142.fxinit`, Final LEP2)

Directly probed from `/cvmfs/opal.cern.ch/db/fullg142.fxinit`:

| GEANT3 Structure (`GFOUT` key) | Measured Count | Details |
|---|---|---|
| `JMATE` (key `2`) | **71** materials & mixtures | Pure elements, composite mixtures (`NLMAT < 0` atom fractions & `NLMAT > 0` weight fractions), radiation & interaction lengths. |
| `JTMED` (key `3`) | **86** tracking media | Material index, magnetic field flag (`IFIELD`), `FIELDM`, `TMAXFD`, `STEMAX`, `DEEMAX`, `EPSIL`, `STMIN`. |
| `JROTM` (key `5`) | **1,042** rotation matrices | Exact 3×3 orthogonal matrices (stored directly in `Q(JR+1..9)` plus GEANT3 6-angle metadata). |
| `JVOLUM` (key `4`) | **622** logical volumes | **3,745** `GSPOS`/`GSPOSP` placements (**708** `GSPOSP` parameterized) + **39** `GSDVN`/`GSDVT` divisions. |
| `JSET` (key `6`) | **17** sensitive detector sets | **103** sensitive volume definitions covering every active OPAL subdetector. |

### Top-Level Volume Hierarchy
- Root mother: **`OPAL`** (`BOX`, half-sizes `7000 × 7000 × 9000 mm` → compact `world_side = 20000*mm`).
- Direct children of `OPAL` (9 placements):
  - `BRL-` (1× `PCON` inner barrel/endcap master envelope: contains `ECA-` ×2, `FDR-`, `FDL-`, `BTU1` beam pipe, `C   ` central detector, `CTP-`, `CP0+` coil/pressure vessel, `EB  `, `HRO+` ×2)
  - `CLD-` (2× forward/cryostat structures)
  - `HB  ` (1× `PGON` barrel HCAL), `HE  ` (2× `PGON` endcap HCAL)
  - `MB  ` (1× `TUBE` barrel muon), `MEL `, `MER ` (2× `BOX` endcap muon)

### GEANT3 Shape Inventory & Lowering to LEPacy Canonical Schema
All **11** GEANT3 shapes used in OPAL lower cleanly to primitives **already supported by `common/dd4hep/`** (zero new C++ shapes required):

| GEANT3 Shape | Count | LEPacy Schema Target | Notes |
|---|---|---|---|
| `BOX` (`1`) | 218 | `box` | Direct (`dx, dy, dz` in mm) |
| `TUBE` (`5`) | 211 | `tube` | Direct (`rmin, rmax, dz`) |
| `TRD1` (`2`) | 74 | `trd` | `dy1 = dy2 = dy` |
| `TUBS` (`6`) | 45 | `tube` | Direct with `phi_start`, `phi_delta` (rad) |
| `PCON` (`12`) | 32 | `polycone` | Direct (`phi_start, phi_delta, z[], rmin[], rmax[]`) |
| `TRAP` (`4`) | 15 | `trap` | Direct (note GEANT3 `JVOLUM` stores `tan(theta)*cos(phi)`, `tan(theta)*sin(phi)`, `tan(alpha1)`, `tan(alpha2)` internally — convert back via `atan`/`atan2`!) |
| `PGON` (`11`) | 10 | `polyhedra` | Direct (`num_sides, phi_start, phi_delta, z[], rmin[], rmax[]`) |
| `CONE` (`7`) | 5 | `cone` | Direct (`dz, rmin1, rmax1, rmin2, rmax2`) |
| `PARA` (`10`) | 5 | `trap` | Analytic exact lowering (`h1=h2=dy`, `bl1=tl1=bl2=tl2=dx`, `alpha1=alpha2=alpha`; `HBK2` has `npar=0`, resolved via `GSPOSP`) |
| `GTRA` (`28`) | 4 | `arb8` | Stereo-wire cells in `CV` (`CVSC`, `CVW1`, `CVW2`, `CVSG`, twist = `-10°`); compute exact 8 twisted corner vertices for `EightPointSolid` (`arb8`) |
| `TRD2` (`3`) | 3 | `trd` | Direct (`dx1, dx2, dy1, dy2, dz`) |

### GEANT3 Divisions Inventory (39 total)
Only **3** simple division axes occur across all 39 divisions in `fullg142.fxinit`:
- **Azimuthal (`IAXIS = 2`):** `TUBE` (17), `TUBS` (4), `PGON` (4), `PCON` (1) → explicit rotated child slices with `dphi = step`.
- **Axial Z (`IAXIS = 3`):** `TUBE` (7), `BOX` (1) → explicit Z-translated child slices with `dz = step / 2`.
- **Cartesian Y (`IAXIS = 2`):** `BOX` (5) → explicit Y-translated child slices with `dy = step / 2`.

---

## 3. Magnetic Field & Tracker Region

- **Magnetic Field (`GUFLD` + `GOFLD` in `gopag144.car` / `gopal144.car`):**
  - Default `FLDFAC = -1.0055` scaled by `4.326 / 4.00` gives nominal central axial field **`B_z = 0.435 T`** (`4.3498 kG`) inside the warm aluminum solenoid coil (`r_max = 2037.5 mm`, `|z| <= 3067.5 mm`).
  - Encoded in `magnetic_fields` as `solenoid_uniform` (`bz = 0.435 T`, `r_max_mm = 2037.5`, `z_min_mm = -3067.5`, `z_max_mm = 3067.5`).
- **DDG4 / `ddsim` Tracker Region (`OPAL.xml`):**
  - `tracker_region_rmax = 2005*mm`, `tracker_region_zmax = 2400*mm` — encloses the entire Central Detector (`C   `: `SI`, `CV`, `CJ`, `CZ`, `r <= 2000 mm`, `|z| <= 2400 mm`), just inside the coil (`CP0+`, `rmin = 2010 mm`) and endcap assemblies.

---

## 4. Per-Subdetector Sensitive Readouts (`17` Active Sets from `JSET`)

All 17 OPAL sensitive detector sets extracted directly from `JSET` map cleanly to dedicated per-subdetector EDM4hep hit collections in `experiments/opal/compact/OPAL.xml`:

| ID | Subdetector | `JSET` Code | Sensitive Volumes (`JSET`) | DD4hep Type | EDM4hep Collection |
|---:|---|---|---|---|---|
| 1 | Silicon Microvertex | `SI` | `SIDE` (1) | `tracker` | `SIHits` |
| 2 | Central Vertex Chamber | `CV` | `CVPC, CVAW, CVAG, CVSC, CVW1, CVW2, CVSG` (7) | `tracker` | `CVHits` |
| 3 | Central Jet Chamber | `CJ` | `CJET, CJ01..CJ24` (25) | `tracker` | `CJHits` |
| 4 | Central Z-Chambers | `CZ` | `CZZD` (1) | `tracker` | `CZHits` |
| 5 | Barrel Time-of-Flight | `TB` | `TPHI` (1) | `tracker` | `TBHits` |
| 6 | Endcap Tile / MIP Plug | `TE` | `TET2, TET3` (2) | `tracker` | `TEHits` |
| 7 | Barrel Presampler | `PB` | `PIPS, POPS, PBP` (3) | `calorimeter` | `PBHits` |
| 8 | Endcap Presampler | `PE` | `PEBC` (1) | `calorimeter` | `PEHits` |
| 9 | Barrel EM Lead-Glass | `EB` | `EBPB, EBLG` (2) | `calorimeter` | `EBHits` |
| 10 | Endcap EM Lead-Glass | `EE` | `EEG1..EEG8` (8) | `calorimeter` | `EEHits` |
| 11 | Barrel Hadron Calorimeter | `HB` | `HBA1..9, HBB1..9, HBC1..9, HBD1..9` (36) | `calorimeter` | `HBHits` |
| 12 | Endcap Hadron Calorimeter | `HE` | `HEPS, HEPN` (2) | `calorimeter` | `HEHits` |
| 13 | Pole-Tip Hadron Calorimeter | `HP` | `HPDE, HPST` (2) | `calorimeter` | `HPHits` |
| 14 | Barrel Muon Chambers | `MB` | `MBCH` (1) | `tracker` | `MBHits` |
| 15 | Endcap Muon Chambers | `ME` | `MEG1..MEG5` (5) | `tracker` | `MEHits` |
| 16 | Forward Detector | `FD` | `FESP, FPZP, FBBQ, FKZP` (`FKLS` passive per `V143`) (4) | `calorimeter` | `FDHits` |
| 17 | Silicon-Tungsten Luminometer | `SW` | `SWSI` (1) | `calorimeter` | `SWHits` |
| 30 | Passive Support & Solenoid | `OPAL_Support` | Beam pipe (`BP`), pressure vessel/coil (`CO`), supports/shields (`OPAL`) | passive | *(loads `0.435 T` solenoid once)* |

*(All `calorimeter` readouts use `<segmentation type="NoSegmentation"/>` so hit positions are reported in exact mm without `10×` unit scaling.)*

---

## 5. Phased Implementation Roadmap

### Phase 0 — Planning & Inventory (**PR #15: `opal-planning`**, *this PR*)
- Document `/cvmfs/opal.cern.ch` inventory, ZEBRA FZ Exchange/Native decoding design, GEANT3 shape/division lowering, magnetic field, and 17-collection readout architecture in `experiments/opal/PLAN.md` and `experiments/opal/README.md`.

### Phase 1 — Pure-Python ZEBRA FZ Reader & Full OPAL Converter (**PR #16: `opal-zebra-converter`**)
- Implement `experiments/opal/tools/gopal2db/`:
  - `zebra_fz.py`: zero-dependency CERNLIB ZEBRA FZ Exchange (`.fxinit`) and Native (`.fzinit`) record + bank + relocation-table parser (also reusable for future GEANT3 ZEBRA experiments).
  - `geant3_zebra.py`: decodes `JMATE`, `JTMED`, `JROTM`, `JVOLUM` (all 11 shapes including `PARA` → `trap` and twisted `GTRA` → `arb8`, all 708 `GSPOSP` instances, all 39 `GSDVN`/`GSDVT` divisions), and `JSET` (`17` sensitive sets).
  - `converter.py` & `cli.py`: maps OPAL volume subtrees cleanly to the 17 active subdetectors + passive support (`BP`, `CO`, `OPAL`), emits `0.435 T` solenoid, writes & validates canonical LEPacy SQLite DB (`python3 -m gopal2db convert ...`).
- Add self-contained synthetic ZEBRA FZ unit tests (`experiments/opal/tests/test_gopal2db.py`, zero CVMFS dependency).
- Verify **100% of OPAL** on real `/cvmfs/opal.cern.ch/db/fullg142.fxinit` (LEP2 1999–2000) AND `/cvmfs/opal.cern.ch/db/fullg134.fzinit` (LEP1 1995) via `lepacy_db validate` and C++ `lepacy_dd4hep_check --experiment opal --expect-bz 0.435`.

### Phase 2 — Compact XML, CTest Integration & Full `ddsim` Validation (**PR #17: `opal-compact-ddsim`**)
- Measure exact OPAL sensitive depths and sibling fanouts across all 17 active subdetectors (verifying transparent-envelope unwrapping in `common/dd4hep/src/LepacyGeometryBuilder.cpp` handles `OPAL → BRL- → C / ECA- / ...` cleanly with zero overlaps and zero duplicate `VolumeID`s).
- Author `experiments/opal/compact/OPAL.xml` with all 17 dedicated EDM4hep `<readout>` collections + `OPAL_Support` (`0.435 T` solenoid).
- Add `experiments/opal/tools` & `LEPACY_OPAL_COMPACT` to `cmake/thislepacy.sh.in` and add self-contained CTest `lepacy_dd4hep_opal_e2e` (`cmake/run_opal_dd4hep_smoke.py`).
- Run full **`ddsim`** Geant4 simulation (`45 GeV` $\mu^-$ isotropic $4\pi$ + forward luminosity cone aimed at `FD` & `SW`) on `/tmp/opal_fullg142.sqlite`, verifying `B(0,0,0) = 0.435 T`, 0 fatal Geant4 errors, and real physical hits across all 17/17 per-subdetector EDM4hep collections.
- Update `experiments/opal/README.md` and top-level `README.md`.
