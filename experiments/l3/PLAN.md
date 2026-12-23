# L3 → DD4hep Revival Plan (`lepacy/l3`)

This document outlines the **CERN EOS L3 DBL3/ZEBRA RZ** geometry & survey inventory, the **Hybrid DBL3/RZ + NIM A** architecture, canonical SQLite → DD4hep pipeline, per-subdetector sensitive-readout design, and phased roadmap to revive the **L3** experiment at CERN's LEP collider in **DD4hep** / **Geant4 (`ddsim`)** using the shared LEPacy pipeline (`common/`).

---

## 1. Authoritative Data Sources: CERN EOS L3 DBL3/RZ Databases + NIM A

Real CERN L3 calibration, geometry, and optical survey databases (**DBL3** stored in **CERNLIB ZEBRA RZ Exchange-mode** binary format) are preserved on CERN EOS under `/eos/experiment/l3/castor2015/db/{90..99,00}/` (locally mounted at `/Users/salzburg/eos/experiment/l3/castor2015/db/`).

### Verified CERNLIB ZEBRA RZ Format & EOS Inventory (`db/99/` + `db/00/scnt`)
All seven readable L3 DBL3 files use **CERNLIB ZEBRA RZ Exchange mode** (`LREC = 1024` big-endian 32-bit words = `4096` bytes/record, 6-bit packed 4-word directory names, 4-word cycle headers encoding `(IREC, IP1, ICYC, NWORDS)` + continuation record `IREC2`, and standard ZEBRA bank payloads with 4-char ASCII bank IDs and IEEE-754 big-endian floats):

| EOS DBL3 File | Root Dir | Size | RZ Dirs | Verified Geometry / Survey Paths & Decoded As-Built Values |
|---|---|---:|---:|---|
| `db/99/ecal` | `/DBEC` | 76.3 MB | 104 | **`/DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA,PHI}`** (`8` keys each): exact as-built BGO **Barrel** 24-ring half-barrels (`±z` front faces `522.31–538.13+ mm`, back faces `762.30–778.12+ mm`, crystal length `240.0 mm`) & **Endcap** 17-ring coordinates (`R = 791.83, 792.25, 793.45, 775.10, 756.71, 740.69 mm…`). **`/DBEC/EGAP/GEOM`** (`4` keys, `AMP` bank `nd=288`): exact EGAP module `(r, θ, φ)` positions (`r = 944.6 / 927.9 mm`, `θ = 0.6955 / 0.6942 rad ≈ 39.8°`). |
| `db/99/hcal` | `/DBHC` | 7.2 MB | 121 | **`/DBHC/HCBAR/HCBGEOM/RINGGEOM`** (`BASE` `nd=56`): exact 9-ring barrel survey (`dx, dy, z, rots`, e.g. Ring 1 `z = -2103.8 mm`, Ring 2 `z = -1576.8 mm`). **`/DBHC/HCBAR/HCBGEOM/BARPOS`** (`BASE` `nd=5`): global barrel shift `(-1.1, -0.8, +2.2) mm`. **`/DBHC/HCBAR/HCBGEOM/CELLPOS`** (`12` keys), **`/DBHC/HCMUF/PARA/GEOM`** + **`/DBHC/HCMUF/SURV`** (`9` keys — active Muon Filter), **`/DBHC/HCAP/HMAP/TOWRAD`** (`84` keys — HCAL Endcaps). |
| `db/99/much` | `/DBMU` | 74.1 MB | 538 | **`/DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER`** (`17` keys, `BUFF` `nd=40`): optical survey **MI/MM/MO** P-chamber radii to `10 µm` (**`MI = 2730.0 mm`**, **`MM = 3756.0 mm`**, **`MO = 5225.0 mm`**). **`/DBMU/CONSTANT/SURVEY/{OCTSURV,ZSURVEY,XSHIMS,YSURVEY/YBRIDGES}`** (`16–34` keys — all 16 barrel octants). **`/DBMU/CONSTANT/FB/GEOCHAM/1`** (`4` keys, `BASE` `nd=26`): Forward-Backward Muon Spectrometer chamber geometry (`1004.7 / 105.0 / 62.0 / 2931.8 mm`). |
| `db/99/tech` | `/DBTE` | 58.7 MB | 134 | **`/DBTE/GEOMETRY/FTC/1`** (`4` keys — Forward Tracking Chambers), **`/DBTE/READOUT/{TEC,Z*CHAMBER,PSF,FTC}`**, **`/DBTE/WIRES/{TECI,TECO,FTC}`** (wire tables & status). |
| `db/99/vsmd` | `/DBVS` | 43.8 MB | 115 | **`/DBVS/ALIGNMENT/ALPAR/1`** (`11` keys, `APAR` `nd=1176`): real SMD 6-DOF alignment shifts/rotations (`dx = +0.212 mm, dy = -0.549 mm, dz = -1.303 mm, dα = -0.9 mrad, dβ = -0.5 mrad, dγ = +2.9 mrad`). **`/DBVS/READOUT/{HYBRIDS,STRIPMAP}`**. |
| `db/99/flum` | `/DBFL` | 129.6 MB | 260 | **`/DBFL/SILICON/GEOMETRY/1`** (`12` keys, `DATA` `nd=700`): SLUM silicon geometry (`z = 2700.0 mm`, `11.25°` = 32-sector pitch). **`/DBFL/BGO/SURVEY/1`** (`12` keys, `DATA` `nd=2708`): LUMI BGO survey (`r_in = 68.0 mm`, `z = -2868.38 mm`). **`/DBFL/SILICON/{SURVEY,BEAMPIPE,SILBGO}`** (`47 / 3 / 120` keys). |
| `db/00/scnt` | `/DBSC` | 0.25 MB | 13 | TDC/ADC calibration slopes & offsets (`db/99/scnt` is mode `0600`; `db/00/scnt` is readable; SCNT mechanical dimensions come from NIM A). |

*(Note: `db/90..db/98` are also present on EOS, enabling epoch-resolved builds such as `l3_1999` LEP2 and `l3_1994` LEP1+SMD. `mc/sil3/*/*.sil3` contains ZEBRA FZ simulated event streams rather than `JVOLUM` dumps.)*

### Hybrid DBL3/RZ + NIM A Architecture (`experiments/l3/tools/l3geo2db/`)
DBL3 stores as-built active-detector positions, crystal coordinates, chamber survey radii, and alignments, while passive structural envelopes (`BP` beam pipe, `STUB` Support Tube, `MAGN` solenoid coil & return yoke) and material compositions are specified in the L3 NIM A construction & upgrade papers:
- **Base L3 Detector:** B. Adeva *et al.*, **Nucl. Instrum. Meth. A 289 (1990) 35–102**.
- **SMD:** M. Acciarri *et al.*, **Nucl. Instrum. Meth. A 351 (1994) 300–312**.
- **BGO Endcaps & Luminosity (SLUM/BGO):** **Nucl. Instrum. Meth. A 340 (1994) 473** & **A 381 (1996) 236**.
- **Forward-Backward Muon Spectrometer (FBSM):** A. Adam *et al.*, **Nucl. Instrum. Meth. A 383 (1996) 342–366**.
- **EGAP Calorimeter:** **Nucl. Instrum. Meth. A 406 (1998) 227**.

We therefore build **`experiments/l3/tools/l3geo2db/`** with two seamless modes writing the exact same LEPacy SQLite schema:
1. **`--dbl3-dir /Users/salzburg/eos/experiment/l3/castor2015/db/99` (As-Built EOS Mode — primary):**
   - Pure-Python **`dbl3_rz.py`** reads the real CERNLIB ZEBRA RZ DBL3 files directly (zero external dependencies) and extracts the as-built BGO barrel/endcap crystal ring coordinates (`ecal`), EGAP module coordinates (`ecal`), HCAL barrel 9-ring survey & global shift (`hcal`), Muon Filter survey (`hcal`), Barrel Muon MI/MM/MO optical survey radii & octant survey (`much`), Forward-Backward Muon chamber geometry (`much`), SMD alignment parameters (`vsmd`), and LUMI/SLUM survey & geometry (`flum`).
   - Combines those live DBL3 numbers with exact NIM A material compositions and passive structures (`BP`, `STUB`, `MAGN`) to produce the canonical `l3_<year>.sqlite` geometry database (recording DBL3 provenance & bank timestamps in `detector_meta`).
2. **`--mode parametric` (Offline / CI Fallback Mode):**
   - Uses the curated NIM A + 1999 DBL3 nominal parameter tables embedded in Python so **GitHub Actions CI, CTest `lepacy_dd4hep_l3_e2e`, and unit tests** run cleanly anywhere without requiring an EOS mount — while unit tests also validate `dbl3_rz.py` end-to-end against synthetic CERNLIB ZEBRA RZ binary fixtures!

---

## 2. L3 Engineering Specifications & Subdetector Map

L3 places its **entire detector—including its massive 3-layer precision muon spectrometer—inside a single octagonal `0.5 T` warm aluminum solenoid** (`r_in ≈ 5.93 m`, `L ≈ 11.9 m`, ~7,800 t iron return yoke), with all inner detectors mounted inside a `4.45 m`-diameter stainless steel **Support Tube** (`STUB`).

### Envelope, Magnetic Field & Tracker Region
- **World box (`L3.xml`):** `world_side = 20000*mm` (20 m cube enclosing the `15.6 m × 15.6 m × 15.0 m` magnet + forward-backward muon doors).
- **Magnetic field (`MAGN`):** Uniform axial solenoid **`B_z = 0.50 T`** inside the octagonal coil bore (`r_max = 5930 mm`, `|z| ≤ 5800 mm`), enclosing SMD, TEC, BGO, HCAL, Muon Filter, and the entire Barrel Muon Spectrometer (`MI`, `MM`, `MO`).
- **DDG4 / `ddsim` tracker region:** `tracker_region_rmax = 505*mm`, `tracker_region_zmax = 520*mm` — encloses `SMD` (`r = 60–77 mm`), `TEC` (`r = 85–469 mm`, `|z| ≤ 490 mm`), and `Z-Chamber` (`r = 472–498 mm`), inside the BGO barrel (`r_in ≈ 522 mm`).

### Complete Subdetector & Readout Inventory (`11` Active Readouts + `3` Passive Support Groups)

| ID | Subdetector | Code | Geometry Source (EOS DBL3 + NIM A) | DD4hep Type | EDM4hep Collection |
|---:|---|---|---|---|---|
| 1 | Silicon Microvertex Detector *(1993+)* | `SMD` | **DBL3 `vsmd` (`/DBVS/ALIGNMENT/ALPAR/1`)** + NIM A 351: 2 double-sided Si layers (`r = 60, 77 mm`), 12 ladders/layer, `300 µm` Si, `|z| ≤ 150 mm`, with DBL3 6-DOF alignment | `tracker` | `SMDHits` |
| 2 | Time Expansion Chamber + Z-Chamber | `TEC` | **DBL3 `tech` (`/DBTE/GEOMETRY/FTC/1`, `WIRES`)** + NIM A 289: Inner TEC (`r = 85..143 mm`, 12 sectors) + Outer TEC (`r = 143..469 mm`, 24 sectors), `80% CO2 / 20% iC4H10`, `|z| ≤ 490 mm`; Z-chamber (`r = 472..498 mm`) | `tracker` | `TECHits` |
| 3 | BGO Electromagnetic Calorimeter | `BGO` | **DBL3 `ecal` (`/DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA,PHI}`)** + NIM A 289/340: $\text{Bi}_4\text{Ge}_3\text{O}_{12}$ ($\rho = 7.13\text{ g/cm}^3$): **Barrel** `7,680` pointing crystals (`2×24` rings × `160` φ, `r_in = 522.3..538+ mm`, `240 mm` length) + **Endcaps** `2 × 1,527` crystals (`17` rings/side) | `calorimeter` | `BGOHits` |
| 4 | Barrel–Endcap Gap Calorimeter *(1996+)* | `EGAP` | **DBL3 `ecal` (`/DBEC/EGAP/GEOM`)** + NIM A 406: Lead-scintillating fiber calorimeter filling `38° < θ < 42°` & `138° < θ < 142°`, `24` trapezoidal modules/side positioned from DBL3 `(r, θ, φ)` | `calorimeter` | `EGAPHits` |
| 5 | Scintillation Counters (TOF) | `SCNT` | NIM A 289 (calibrations in `db/00/scnt`): `30` barrel plastic scintillator bars (`r = 865..875 mm`, `|z| ≤ 1450 mm`) + `2 × 16` endcap tiles (`r = 450..820 mm`, `|z| = 1005 mm`) | `tracker` | `SCNTHits` |
| 6 | Hadron Calorimeter (Barrel + Endcaps) | `HCAL` | **DBL3 `hcal` (`/DBHC/HCBAR/HCBGEOM/{RINGGEOM,BARPOS}`, `/DBHC/HCAP/HMAP/TOWRAD`)** + NIM A 289: **Barrel** `9` rings × `16` modules (`144` modules, `r = 885..1795 mm`, `5 mm` depleted U + brass/gas PWC layers, exact DBL3 ring `z` & shifts); **Endcaps (`HC1/HC2/HC3`)** 3 rings/side | `calorimeter` | `HCALHits` |
| 7 | Active Muon Filter | `MUFT` | **DBL3 `hcal` (`/DBHC/HCMUF/{PARA/GEOM,SURV}`)** + NIM A 289: `8` octants inside Support Tube (`r = 1810..2130 mm`, `|z| ≤ 2000 mm`), `6` brass absorber plates interleaved with `5` PWC layers | `calorimeter` | `MUFTHits` |
| 8 | Barrel Precision Muon Spectrometer | `MUB` | **DBL3 `much` (`/DBMU/CONSTANT/SURVEY/YSURVEY/YCHAMBER`, `OCTSURV`, `ZSURVEY`)** + NIM A 289: `2` wheels (`±z`) × `8` octants = `16` octants inside `0.5 T` solenoid (`|z| ≤ 5600 mm`), as-built survey P-chamber radii **`MI = 2730.0 mm`**, **`MM = 3756.0 mm`**, **`MO = 5225.0 mm`** + Z-chambers (`Ar/C2H6`) | `tracker` | `MUBHits` |
| 9 | Forward-Backward Muon Spectrometer *(1995+)* | `MUF` | **DBL3 `much` (`/DBMU/CONSTANT/FB/GEOCHAM/1`)** + NIM A 383: `96` large drift chambers (**FI**, **FM**, **FO** — `16` sectors × `3` layers × `2` sides, `|z| = 5800..7200 mm`) flanking the magnet doors | `tracker` | `MUFHits` |
| 10 | BGO Luminosity Monitor | `LUMI` | **DBL3 `flum` (`/DBFL/BGO/SURVEY/1`, `/DBFL/SILICON/SILBGO/1`)** + NIM A 381: `2 × 304` BGO crystals (`260 mm` long, centered at DBL3 `|z| = 2868.4 mm`, `r_in = 68.0 mm`) | `calorimeter` | `LUMIHits` |
| 11 | Silicon Luminosity Tracker *(1993+)* | `SLUM` | **DBL3 `flum` (`/DBFL/SILICON/{GEOMETRY,SURVEY}/1`)** + NIM A 381: `3`-layer silicon strip tracker (`|z| ≈ 2620–2700 mm`, `32` sectors of `11.25°`, `r = 66..190 mm`) | `tracker` | `SLUMHits` |
| 30 | Passive Support & `0.5 T` Magnet | `L3_Support` | NIM A 289 (+ `flum` `BEAMPIPE/1`): Be/stainless beam pipe (`BP`), Stainless Support Tube (`STUB`, `r = 2170..2225 mm`), octagonal Al solenoid coil & ~7,800 t iron yoke + doors (`MAGN`, `r = 5930..7900 mm`) | passive | *(loads `0.50 T` solenoid once)* |

*(All `calorimeter` readouts use `<segmentation type="NoSegmentation"/>` for exact hit positions in mm; repeated crystals, modules, and octants are built once and placed repeatedly for optimal DD4hep/Geant4 volume deduplication.)*

---

## 3. Phased Implementation Roadmap

### Phase 0 — Planning & EOS DBL3/RZ Discovery (**PR #19: `l3-planning`** ✅ + **PR #20: `l3-dbl3-plan`**, *this PR*)
- PR #19 established the initial L3 NIM A engineering blueprint and 11-readout map.
- PR #20 updates the plan after discovering and decoding the real CERN EOS L3 **DBL3 / CERNLIB ZEBRA RZ** databases (`/eos/experiment/l3/castor2015/db/{90..99,00}/`), upgrading the L3 architecture to a **Hybrid DBL3/RZ + NIM A** pipeline with offline CI fallback.

### Phase 1 — Pure-Python ZEBRA RZ DBL3 Reader, L3 Geometry Builder & Unit Tests (**PR #21: `l3-dbl3-builder`**)
- Implement `experiments/l3/tools/l3geo2db/`:
  - **`dbl3_rz.py`**: Pure-Python CERNLIB ZEBRA RZ Exchange-mode reader (`LREC = 1024`, 6-bit directory names, multi-record directories, cycle/continuation record unpacking, ZEBRA bank header parser, IEEE-754 float/int decoding, and DBL3 bank extractors for `ecal`, `hcal`, `much`, `tech`, `vsmd`, `flum`).
  - **`materials.py`**: Exact L3 materials & mixtures (Be, Si, $\text{Bi}_4\text{Ge}_3\text{O}_{12}$ BGO, depleted U-238, brass, stainless steel, Pb-scintillating fiber, Al coil, iron yoke, `CO2/iC4H10`, `Ar/CO2`, `Ar/C2H6`, plastic scintillator, carbon-fiber alveoli, vacuum/air).
  - **`subdetectors.py`**: Overlap-free builders for all 11 active subdetectors (`SMD`, `TEC`, `BGO`, `EGAP`, `SCNT`, `HCAL`, `MUFT`, `MUB`, `MUF`, `LUMI`, `SLUM`) and passive envelopes (`BP`, `STUB`, `MAGN`), consuming extracted DBL3 parameters when `--dbl3-dir` is given and falling back cleanly to curated nominal parameters in `--mode parametric` (`lep2` / `lep1` epochs).
  - **`converter.py` & `cli.py`**: CLI with `inspect` (walk/dump any EOS DBL3 RZ file) and `build` (`python3 -m l3geo2db build --dbl3-dir /Users/salzburg/eos/experiment/l3/castor2015/db/99 -o /tmp/l3_1999.sqlite --validate`, plus `--mode parametric`).
- Add comprehensive self-contained unit tests (`experiments/l3/tests/test_l3geo2db.py`) testing both the ZEBRA RZ binary reader (using synthetic RZ fixtures) and full parametric SQLite generation + schema validation (automatically run by CTest `lepacy_python_l3` and GitHub Actions pytest).
- Verify live EOS `db/99` (`l3_1999.sqlite`) and `db/94` (`l3_1994.sqlite`) builds directly in C++ `lepacy_dd4hep_check --experiment l3 --expect-bz 0.5`.

### Phase 2 — Compact XML, CTest & Full `ddsim` Validation (**PR #22: `l3-compact-ddsim`**)
- Author `experiments/l3/compact/L3.xml` with all 11 dedicated per-subdetector EDM4hep readouts + `L3_Support` (`0.5 T` solenoid).
- Add `experiments/l3/tools` & `LEPACY_L3_COMPACT` to `cmake/thislepacy.sh.in` and add self-contained CTest `lepacy_dd4hep_l3_e2e` (`cmake/run_l3_dd4hep_smoke.py`).
- Run full **`ddsim`** Geant4 simulation (`45 GeV` $\mu^-$ isotropic $4\pi$ + forward luminosity cone aimed at `LUMI`/`SLUM`) on the EOS `db/99`-built `l3_1999.sqlite`, verifying `B(0,0,0) = 0.5000 T`, `B(3756,0,0) = 0.5000 T` (inside the MM muon layer!), 0 fatal errors / 0 overlaps / 0 duplicate VolumeIDs, and real physical hits across **ALL 11/11** L3 EDM4hep hit collections.
- Update `experiments/l3/README.md` and top-level `README.md`, completing all **4/4 LEP detectors (ALEPH, DELPHI, L3, OPAL)** in LEPacy!
