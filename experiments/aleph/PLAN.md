# ALEPH → DD4hep Conversion Plan

> **Status:** Draft for review and sign-off (`aleph-planning`). Implementation PRs will start after sign-off.

## 1. Objective

Revive the **ALEPH** (*Apparatus for LEP pHysics*) detector in **DD4hep** / **Geant4 (`ddsim`)** using the exact same shared LEPacy pipeline already proven on DELPHI:

```text
/cvmfs/aleph.cern.ch (ADBSCONS BOS DAF + GALEPH 3.09 geom)
        │
        ▼  experiments/aleph/tools/galeph2db  (pure Python, zero Fortran/CERNLIB)
aleph_<epoch>.sqlite              (common/schema/lepacy_db.sql)
        │
        ▼  common/dd4hep/LepacySQLiteDetector  (already built!)
experiments/aleph/compact/ALEPH.xml ──► DD4hep / Geant4 (ddsim) / EDM4hep / ACTS
```

Because `common/schema/lepacy_db.sql`, `common/python/lepacy_db/`, and `common/dd4hep/` already support GEANT3 `GSROTM` 6-angle rotations (`Transform3D.from_geant3_angles`), `tracking_media`, `atom`/`mass`/`volume` material mixtures, `ADBR` `setup_codes_json`, volume deduplication, and per-subdetector `SensitiveDetector` readouts, **no new C++ DD4hep geometry plugin is needed** for ALEPH.

---

## 2. Authoritative Source Material (Verified on `/cvmfs/aleph.cern.ch`)

| Resource | Path on `/cvmfs/aleph.cern.ch` | Role |
| :--- | :--- | :--- |
| **ADBSCONS Binary Database (final `314`)** | `i386_redhat42/dbase/adbs314.daf` (13.1 MB) | Native little-endian IEEE 32-bit BOS Direct-Access File (`3,200` × 4 KB records; `2,884` `(NAME, NR)` banks across `484` unique bank names). Directly readable in pure Python (~60 lines). |
| **Portable EPIO Archive** | `reference/dbase/adbs314.epio` (11.2 MB) | Portable sequential BOS EPIO backup of the same database. |
| **BOS Bank Format Dictionary** | `reference/dbase/bankal.fmt` (1,331 banks) & `reference/doc/sbank.lbf` (40k lines) | Exact column types (`I`, `F`, `A`) and human-readable field documentation for every ADBSCONS bank. |
| **GALEPH 3.09 Geometry Source** | `reference/cvs/gal309/geom/*.F` (26 files, ~200 KB) | Complete GEANT3 detector construction: master driver `ageome.F`, generic DB builder `aggean.F`, envelope validator `agchck.F`, and all subdetector routines. |
| **Geometry Manuals** | `reference/cvs/gal309/doc/agdoc.doc` + per-detector `*.doc` | Reference documentation of the `ALEF` volume hierarchy, coordinate conventions, and subdetectors. |

---

## 3. Measured Database & Code Inventory (`adbs314.daf` + `gal309/geom/`)

A programmatic scan of `adbs314.daf` and all 26 Fortran files in `gal309/geom/` yields:

### 3.1 Historical Epochs (`ADBR` Bank, `NR=0`: 18 Epochs, 1989–2000)

ALEPH versions geometry by period / run number via `ADBR`, mapping each run range to per-subdetector setup codes:

| Epoch | Period | First Run | `BP` | `VD` | `IT` | `TP` | `EC` | `LC` | `SA` | `HC` | `MU` | `GE` | `SI` | Notes |
| :--- | :---: | ---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **LEP1 early** | `198900` | 2001 | 1 | 1 | 1 | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 0 | Initial Z-pole startup (pre-SCAL) |
| **LEP1 Z-pole peak** | `199400` | 25000 | 3 | 6 | 4 | 5 | 6 | 4 | 1 | 5 | 1 | 2 | 3 | VDET-I (`agvf92`), SATR+SCAL installed |
| **LEP1.5 VDET-II** | `199510` | 40000 | 3 | 8 | 6 | 6 | 6 | 5 | 2 | 6 | 1 | 2 | 5 | First VDET-II (longer double-sided silicon) |
| **LEP2 final baseline** | `200000` | 53000 | 4 | 12 | 9 | 9 | 13 | 7 | 3 | 11 | 1 | 2 | 10 | Full LEP2 geometry (`agvf96`, non-overlapping VDET-II faces) |

### 3.2 Two-Tier Geometry Architecture in GALEPH

| Tier | Subdetectors | GALEPH Routine(s) | Mechanism & LEP2 Bank Sizes |
| :--- | :--- | :--- | :--- |
| **Tier 1: Pure `AGGEAN` DB-driven** | **Beam Pipe (`BP`)** | `agbeam.F` → `AGGEAN('BP')` | `BMAT(4):4`, `BMIX(4):5`, `BTME(4):7`, `BVOL(4):46`, `BPCO(4):16`, `BPOS(4):107`, `BROT(2):1` |
| **Tier 1: Pure `AGGEAN` DB-driven** | **ITC (`IT`)** | `agitch.F` → `AGGEAN('IT')` | `IMAT(2):4`, `IMIX(4):1`, `ITME(1):6`, `IVOL(2):11`, `IPCO(2):6`, `IPOS(3):13` |
| **Tier 1: `AGGEAN` + Face Loop** | **VDET (`VD`)** | `agvdet.F` → `AGGEAN('VD')` + `agvf96.F` (LEP2) / `agvf92.F` (LEP1) | `VMAT(8):8`, `VMIX(8):21`, `VTME(8):24`, `VVOL(8):49`, `VPCO(8):2`, `VPOS(8):78`, `VROT(15)` + face placement from `VSLT`/`VGEP` |
| **Tier 1: `AGGEAN` + Mod Loop** | **SCAL (`SI`)** | `agscal.F` → `AGGEAN('SI')` + `agsi92.F` | `SMAT(1):5`, `SMIX(1):12`, `STME(1):19`, `SVOL(1):39`, `SPOS(6):44`, `SROT(1):2` |
| **Tier 2: Parametric GEANT3** | **Envelope (`ALEF`)** | `ageome.F`, `agchck.F`, `agemat.F` | 27 base GEANT3/ALEPH materials, `CDET`, `PASV`/`PASW`, `ECBL`/`ECEA`/`ECEB`, `COIL`, `QUEA`/`QUEB`, `HCBL`/`HCEA`/`HCEB`, `MUON` |
| **Tier 2: Parametric GEANT3** | **TPC (`TP`)** | `agtpch.F` (16.7 KB) | Field cages, endplates, drift gas (`TPHF`), read from `TGEO`/`TGMA`/`TPGE`/`TMAT` |
| **Tier 2: Parametric GEANT3** | **ECAL (`EC`)** | `agecal.F` (23.4 KB) + `agecpm.F` (10.5 KB) | 12 barrel + 2×12 endcap Pb/wire-chamber modules (`EBS1`–`3`, `ECS0`–`3`, `EDS0`–`3`) |
| **Tier 2: Parametric GEANT3** | **Coil & Quads (`CO`, `QU`)** | `agcoil.F` (8.7 KB), `agquad.F` (4.5 KB) | Superconducting solenoid (`1.5 T`, `COG1`) and low-$\beta$ quadrupoles (`QUG1`) |
| **Tier 2: Parametric GEANT3** | **HCAL (`HC`)** | `aghcal.F` (19.4 KB) | 24 barrel + 2×6 endcap Fe/streamer-tube modules (`HBLA`/`HBL1`/`HBL2`/`HCLA`) |
| **Tier 2: Parametric GEANT3** | **Muon Chambers (`MU`)** | `agmuch.F` (20.7 KB) | Barrel (`MUB1/2`), middle-angle (`MUM1/2`), and endcap (`MUC1/2`) double-layer streamer tubes |
| **Tier 2: Parametric GEANT3** | **LCAL (`LC`)** | `aglcal.F` (25.3 KB) | Pb/wire luminosity calorimeter (`LSCI`, `LC12`, `LCS3`) |
| **Tier 2: Parametric GEANT3** | **SATR / SAMBA (`SA`)** | `agsatr.F` (17.2 KB), `agsmba.F` | LEP1 pre-1992 small-angle tracker (`SABA`; superseded by SCAL in 1992+) |

### 3.3 Shape Primitives (Only 7 GEANT3 Shapes Across All of ALEPH!)

| GEANT3 Shape | Where Used | Target Canonical `lepacy_db` Shape | Target DD4hep / TGeo Solid | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `TUBE` | `AGGEAN` (180) + `ageome`/`agtpch`/`agcoil`/`agquad`/`aghcal`/`aglcal`/`agmuch`/`agsatr` | `tube` | `dd4hep::Tube` | Exact 1-to-1 (`cm` → `mm`). |
| `TUBS` | `AGGEAN` (45) + `agecal`/`aghcal`/`aglcal`/`agmuch`/`agtpch` | `tube` | `dd4hep::Tube` | `phi1, phi2` → `phi_start, phi_delta` (`deg` → `rad`). |
| `PCON` | `AGGEAN` (13) + `ageome`/`agecal`/`aghcal`/`agmuch` | `polycone` | `dd4hep::Polycone` | Exact 1-to-1 (`z`, `rmin`, `rmax`). |
| `BOX` | `AGGEAN` (45) + `agecal`/`aghcal`/`aglcal`/`agmuch`/`agsatr` | `box` | `dd4hep::Box` | Exact 1-to-1 (GEANT3 already uses half-lengths). |
| `TRD1` | `AGGEAN` (8) + `agecal`/`agsatr` | `trd` | `dd4hep::Trd2` | `dy1 = dy2 = dy`. |
| `TRAP` | `AGGEAN` (1) + `aghcal`/`aglcal` | `trap` | `dd4hep::Trap` | Exact 1-to-1 (GEANT3 11-parameter trapezoid). |
| `PARA` | 1 volume (`HBN2` in `aghcal.F`) | `trap` (or `arb8`) | `dd4hep::Trap` (`EightPointSolid`) | Special case of `TRAP` with `h1=h2=dy`, `bl1=tl1=bl2=tl2=dx`, `alpha1=alpha2=alpha`. |

*(Zero boolean solids! Zero custom tessellated mirrors! `GSDVN`/`GSDVT` divisions expand cleanly into repeated `placements` sharing the same `logical_volume` template, preserving full DD4hep/Geant4 volume deduplication.)*

### 3.4 Authoritative Sensitive Volumes (`IAGSEN` in `gal309/geom/`) & Per-Subdetector Readouts

Unlike DELPHI (where sensitive volumes had to be inferred from materials), GALEPH explicitly registers every active volume in `IAGSEN(IAGSLV, 1)`:

| Subdetector | GALEPH `IAGSEN` Volume(s) | `sensitive_type` | EDM4hep Collection |
| :--- | :--- | :--- | :--- |
| **VDET (`VD`)** | `VWSS` (LEP2 `96`–`00`) / `VDWS` (LEP1 `91`–`95`) | `tracker` | `VDHits` (`SimTrackerHitCollection`) |
| **ITC (`IT`)** | `ITC ` | `tracker` | `ITCHits` (`SimTrackerHitCollection`) |
| **TPC (`TP`)** | `TPHF` | `tracker` | `TPCHits` (`SimTrackerHitCollection`) |
| **ECAL (`EC`)** | `EBS1`–`3` (barrel), `ECS0`–`3`, `EDS0`–`3` (endcaps) | `calorimeter` | `ECALHits` (`SimCalorimeterHitCollection`) |
| **HCAL (`HC`)** | `HBLA`, `HBL1`, `HBL2` (barrel), `HCLA` (endcap) | `calorimeter` | `HCALHits` (`SimCalorimeterHitCollection`) |
| **MUON (`MU`)** | `MUB1`, `MUB2`, `MUM1`, `MUM2`, `MUC1`, `MUC2` | `tracker` | `MUONHits` (`SimTrackerHitCollection`) |
| **LCAL (`LC`)** | `LSCI`, `LC12`, `LCS3` | `calorimeter` | `LCALHits` (`SimCalorimeterHitCollection`) |
| **SCAL (`SI`)** | `SSIL` | `calorimeter` | `SCALHits` (`SimCalorimeterHitCollection`) |
| **SATR (`SA`)** *(LEP1)* | `SABA` | `tracker` | `SATRHits` (`SimTrackerHitCollection`) |

---

## 4. Proposed Architecture (`experiments/aleph/tools/galeph2db/`)

A clean, zero-dependency Python package under `experiments/aleph/tools/galeph2db/` reusing `common/python/lepacy_db/`:

1. **`bos_daf.py` — Pure-Python BOS DAF Reader:**
   - Parses `adbs314.daf` directly (header record 3, 20 directory records `3181`–`3200`, multi-record bank assembly) and parses `bankal.fmt` to decode `I`/`F`/`A` columns into typed rows.
   - Resolves `ADBR` epoch periods (e.g. `--period 200000` for LEP2 or `--period 199400` for LEP1) to per-subdetector setup codes (`GTSTUP` + `ALGTDB` nearest-`<=` bank lookup).
2. **`geant3_builder.py` — Virtual GEANT3 Geometry Recorder:**
   - Implements lightweight Python equivalents of `GSMATE`, `GSMIXT` (`atom`/`mass`/`volume`), `GSTMED`, `GSROTM` (using `Transform3D.from_geant3_angles`), `GSVOLU`, `GSPOS`, `GSDVN`/`GSDVT`/`GSDVX`, and `IAGSEN` tagging.
   - Records every material, medium, solid, logical volume, and placement directly into `LepacyDatabase`, preserving template sharing (each `GSVOLU` → one `logical_volume` row) and emitting clean subsystem labels (`BP`, `VD`, `IT`, `TP`, `EC`, `CO`, `QU`, `HC`, `MU`, `LC`, `SI`, `SA`).
3. **`aggean.py` — Generic `AGGEAN` Engine:**
   - Faithful Python port of `aggean.F` (13 KB), immediately constructing **Beam Pipe (`BP`)**, **VDET (`VD`)**, **ITC (`IT`)**, and **SCAL (`SI`)** directly from ADBSCONS `<D>MAT`/`MIX`/`TME`/`VOL`/`PCO`/`POS`/`ROT` tables, plus the compact face/module loops (`agvf96`/`agvf92`, `agsi92`).
4. **Parametric Subdetector Modules (`tpc.py`, `ecal.py`, `coil_quad.py`, `hcal.py`, `muon.py`, `lcal.py`):**
   - Clean, direct ports of the corresponding `gal309/geom/ag*.F` routines calling our virtual GEANT3 builder — reading all numerical constants from `adbs314.daf` (zero hard-coded magic tables).
5. **Compact XML (`experiments/aleph/compact/ALEPH.xml`):**
   - Invokes the existing shared `LepacySQLiteDetector` plugin with per-subdetector `<readout>` collections (`VDHits`, `ITCHits`, `TPCHits`, `ECALHits`, `HCALHits`, `MUONHits`, `LCALHits`, `SCALHits`), passive `ALEPH_Support` (carrying the `1.5 T` solenoid field once), and `tracker_region_rmax`/`tracker_region_zmax` constants for `ddsim`.

---

## 5. Phased Implementation Roadmap

Each phase is a focused `<detector>-<task>` PR with unit tests and its own provenance artifact (`experiments/aleph/tasks/pr<N>-<task>.md`):

| Phase | Branch / PR | Scope & Deliverables | Exit / Verification Criteria |
| :---: | :--- | :--- | :--- |
| **0** | `aleph-planning` *(this PR)* | Survey `/cvmfs/aleph.cern.ch`, verify `adbs314.daf` decoding & `gal309/geom/` inventory, define architecture and milestones. | Signed off by reviewer. |
| **1** | `aleph-bos-aggean` | `experiments/aleph/tools/galeph2db/` core (`bos_daf.py`, `geant3_builder.py`, `aggean.py`, `ageome` envelopes & base materials), **Beam Pipe (`BP`) + VDET (`VD`, LEP2 `agvf96` + LEP1 `agvf92`) + ITC (`IT`) + SCAL (`SI`, `agsi92`)**, CLI, fixtures & unit tests. | Converts `adbs314.daf` (`--period 200000` and `199400`) into validated SQLite (`lepacy-db validate` passes); loads cleanly into `lepacy_dd4hep_check` with `1.5 T` solenoid. |
| **2** | `aleph-tpc-ecal` | Parametric builders for **TPC (`agtpch.F`)**, **ECAL (`agecal.F` + `agecpm.F` + `agemat.F`)**, **Coil (`agcoil.F`)**, and **Quadrupoles (`agquad.F`)**. | Full inner + EM calorimeter ALEPH validates in SQLite and DD4hep; radial/z envelopes match `agchck.F` (`AGLIMR`/`AGLIMZ`). |
| **3** | `aleph-hcal-muons-lcal` | Parametric builders for **HCAL (`aghcal.F`)**, **Muon chambers (`agmuch.F`)**, **LCAL (`aglcal.F`)**, and optional LEP1 **SATR (`agsatr.F`)**. | Complete 100% ALEPH geometry converts cleanly for both LEP2 (`200000`) and LEP1 (`199400`). |
| **4** | `aleph-compact-ddsim` | `experiments/aleph/compact/ALEPH.xml` with per-subdetector sensitive readouts (`VDHits`..`SCALHits`), `CMakeLists.txt` CTest smoke test, and `README.md` recipe. | `ctest` passes; `ddsim` simulates isotropic + forward `45 GeV` $\mu^-$ events with zero fatal Geant4 errors, `B(0,0,0) = 1.50 T`, and real hits in all 8 LEP2 EDM4hep collections. |
| **5** | `aleph-validation` | TGeo overlap audit, radial/polar material budget ($X/X_0(\theta)$ and $\lambda_I$) cross-check against published ALEPH NIM performance papers (NIM A294 / A360), and `actsvg` cross-sections. | Quantitative validation report committed under `experiments/aleph/`. |

---

## 6. Decisions Needed for Sign-Off

1. **Primary baseline epoch:** Confirm starting with **LEP2 final (`200000`, VDET-II `agvf96` + SCAL)** as the default epoch in `ALEPH.xml`, while also testing **LEP1 Z-pole (`199400`, VDET-I `agvf92`)** through `--period 199400`.
2. **Pure-Python BOS DAF reader (`adbs314.daf`):** Confirm our pure-Python reader for `/cvmfs/aleph.cern.ch/i386_redhat42/dbase/adbs314.daf` (zero Fortran/CERNLIB build required, runs natively on macOS ARM64 & GitHub Actions CI) is preferred over compiling legacy GALEPH/CERNLIB.
3. **Phasing:** Confirm splitting implementation into Phase 1 (`aleph-bos-aggean`: BOS reader + virtual GEANT3 + `BP`/`VD`/`IT`/`SI`) → Phase 2 (`TPC`/`ECAL`/`COIL`/`QUAD`) → Phase 3 (`HCAL`/`MUON`/`LCAL`) → Phase 4 (`ALEPH.xml` + `ddsim` + CTest), or let me know if you prefer combining Phases 1–3 into fewer larger PRs.
