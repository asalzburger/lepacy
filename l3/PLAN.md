# L3 → DD4hep Revival Plan (`lepacy/l3`)

This document outlines the source assessment, published engineering specifications, canonical SQLite → DD4hep architecture, per-subdetector sensitive-readout design, and phased roadmap to revive the **L3** experiment at CERN's LEP collider in **DD4hep** / **Geant4 (`ddsim`)** using the shared LEPacy pipeline (`common/`).

---

## 1. Source Availability & Dual-Track Architecture

Unlike DELPHI (`/cvmfs/delphi.cern.ch`), ALEPH (`/cvmfs/aleph.cern.ch`), and OPAL (`/cvmfs/opal.cern.ch`), the legacy L3 GEANT3 simulation program **`SIL3`** (*Simulation L3*) and its ZEBRA geometry dumps are **not** currently mounted on CVMFS or published in a public repository (archived offline on internal CERN tapes).

However, L3 is the most geometrically regular and cleanly specified of all four LEP detectors in the peer-reviewed instrumentation literature. We therefore adopt a **dual-track architecture** feeding the exact same LEPacy SQLite schema and `L3.xml` compact description:

1. **Track A — Publication-Grade Parametric Builder (`l3/tools/l3geo2db/`, immediate & self-contained):**
   - Pure-Python parametric builder encoding the exact as-built dimensions, materials, crystal/module segmentations, and LEP1/LEP2 epoch configurations from the authoritative L3 NIM A construction & upgrade papers:
     - **Base L3 Detector:** B. Adeva *et al.* (L3 Collaboration), *"The construction of the L3 experiment"*, **Nucl. Instrum. Meth. A 289 (1990) 35–102**.
     - **Silicon Microvertex Detector (SMD):** M. Acciarri *et al.*, **Nucl. Instrum. Meth. A 351 (1994) 300–312**.
     - **BGO Endcaps & Luminosity Monitor (SLUM/BGO):** **Nucl. Instrum. Meth. A 340 (1994) 473** & **A 381 (1996) 236**.
     - **Forward-Backward Muon Spectrometer (FBSM):** A. Adam *et al.*, **Nucl. Instrum. Meth. A 383 (1996) 342–366**.
     - **EGAP Lead-Scintillating Fiber Calorimeter:** **Nucl. Instrum. Meth. A 406 (1998) 227**.
   - Zero external CVMFS dependency — every epoch (`l3_lep2` final 1996–2000 and `l3_lep1` 1990–1992 pre-SMD/FBSM/EGAP) builds reproducibly anywhere and validates directly in `lepacy_db`, `lepacy_dd4hep_check`, and `ddsim`.
2. **Track B — Drop-In `SIL3` ZEBRA FZ Compatibility (future-ready):**
   - If an archived `SIL3` GEANT3 `GSAVE('INIT')` ZEBRA FZ dump is recovered from CERN DPHEP archives, our existing pure-Python CERNLIB ZEBRA FZ Exchange/Native reader (`zebra_fz.py` from `opal/tools/gopal2db/`) can be plugged in as an alternate front-end writing the exact same `l3` SQLite tables and subsystem tags — with zero changes to `L3.xml` or `common/dd4hep/`.

---

## 2. L3 As-Built Engineering Specifications & Subdetector Map

L3 is distinguished from the other three LEP detectors by placing its **entire detector—including its massive 3-layer precision muon spectrometer—inside a single enormous octagonal `0.5 T` warm aluminum solenoid** (`r_in ≈ 5.93 m`, `L ≈ 11.9 m`, ~7,800 t iron return yoke), with all inner detectors mounted inside a `4.45 m`-diameter stainless steel **Support Tube** (`STUB`).

### Envelope, Magnetic Field & Tracker Region
- **World box (`L3.xml`):** `world_side = 20000*mm` (20 m cube enclosing the `15.6 m × 15.6 m × 15.0 m` magnet + forward-backward muon doors).
- **Magnetic field (`MAGN`):** Uniform axial solenoid **`B_z = 0.50 T`** inside the octagonal coil bore (`r_max = 5930 mm`, `|z| <= 5800 mm`), enclosing SMD, TEC, BGO, HCAL, Muon Filter, and the entire Barrel Muon Spectrometer (`MI`, `MM`, `MO`). *(Note: L3's LEP2 forward-backward magnet doors carried an additional 1.2 T toroidal field; the baseline `solenoid_uniform` models the primary 0.5 T solenoid cleanly, with toroidal door field extensibility via `magnetic_fields`.)*
- **DDG4 / `ddsim` tracker region:** `tracker_region_rmax = 505*mm`, `tracker_region_zmax = 520*mm` — encloses `SMD` (`r = 60–77 mm`), `TEC` (`r = 85–469 mm`, `|z| ≤ 490 mm`), and `Z-Chamber` (`r = 472–498 mm`), just inside the BGO barrel (`r_in = 520 mm`).

### Complete Subdetector & Readout Inventory (`11` Active Readouts + `3` Passive Support Groups)

| ID | Subdetector | Subsystem Code | Published As-Built Geometry & Materials | DD4hep Type | EDM4hep Collection |
|---:|---|---|---|---|---|
| 1 | Silicon Microvertex Detector *(LEP2 / 1993+)* | `SMD` | 2 concentric double-sided Si layers (`r = 60, 77 mm`), 12 ladders/layer, `300 µm` Si, active length `300 mm` (`|z| ≤ 150 mm`, `22° ≤ θ ≤ 158°`) | `tracker` | `SMDHits` |
| 2 | Time Expansion Chamber + Z-Chamber | `TEC` | Inner TEC (`r = 85..143 mm`, 12 sectors) + Outer TEC (`r = 143..469 mm`, 24 sectors), `80% CO2 / 20% iC4H10` gas, `|z| ≤ 490 mm`; 2-layer Z-chamber at `r = 472..498 mm` | `tracker` | `TECHits` |
| 3 | BGO Electromagnetic Calorimeter | `BGO` | $\text{Bi}_4\text{Ge}_3\text{O}_{12}$ ($\rho = 7.13\text{ g/cm}^3$, $X_0 = 11.2\text{ mm}$): **Barrel** `7,680` pointing tapered crystals (`48` polar rings × `160` $\phi$, `42° < θ < 138°`, `r_in = 520 mm`, `240 mm` = `21.4 X0`, `20×20 → 30×30 mm²`) + **Endcaps** `2 × 1,527` crystals (`11.6° < θ < 38°`, `|z| = 740..980 mm`) | `calorimeter` | `BGOHits` |
| 4 | Barrel–Endcap Gap Calorimeter *(LEP2 / 1996+)* | `EGAP` | Lead-scintillating fiber ("spaghetti") calorimeter filling `38° < θ < 42°` & `138° < θ < 142°`, `24` trapezoidal modules per side (`r = 520..760 mm`, `|z| = 590..730 mm`) | `calorimeter` | `EGAPHits` |
| 5 | Scintillation Counters (TOF) | `SCNT` | `30` barrel plastic scintillator bars (`r = 865..875 mm`, `|z| ≤ 1450 mm`) + `2 × 16` endcap scintillator tiles (`r = 450..820 mm`, `|z| = 1005 mm`) | `tracker` | `SCNTHits` |
| 6 | Hadron Calorimeter (Barrel + Endcaps) | `HCAL` | **Barrel:** `9` rings × `16` modules (`144` modules, `r = 885..1795 mm`, `|z| ≤ 2350 mm`), alternating `5 mm` depleted uranium plates ($\rho = 18.95\text{ g/cm}^3$) & brass/gas PWC layers (`80% Ar / 20% CO2`, ~50–58 layers). **Endcaps (`HC1/HC2/HC3`):** 3 concentric rings/side (`|z| = 1050..2350 mm`, `r = 250..1750 mm`) | `calorimeter` | `HCALHits` |
| 7 | Active Muon Filter | `MUFT` | `8` octants inside Support Tube (`r = 1810..2130 mm`, `|z| ≤ 2000 mm`), `6` brass absorber plates (`65 mm` total brass, `1.03 λ_I`) interleaved with `5` PWC layers | `calorimeter` | `MUFTHits` |
| 8 | Barrel Precision Muon Spectrometer | `MUB` | `2` wheels (`±z`) × `8` octants = `16` octants inside `0.5 T` solenoid (`|z| ≤ 5600 mm`): 3 radial P-chamber layers **MI** (`r = 2530 mm`), **MM** (`r = 3990 mm`), **MO** (`r = 5440 mm`, `2.91 m` lever arm) + Z-chambers (`61.5% Ar / 38.5% C2H6`) | `tracker` | `MUBHits` |
| 9 | Forward-Backward Muon Spectrometer *(LEP2 / 1995+)* | `MUF` | `96` large drift chambers (**FI**, **FM**, **FO** — `16` sectors × `3` layers × `2` sides, `r = 1400..4700 mm`, `|z| = 5800..7200 mm`) flanking the magnetized iron magnet doors | `tracker` | `MUFHits` |
| 10 | BGO Luminosity Monitor | `LUMI` | `2 × 304` BGO crystals (`260 mm` long, `|z| = 2730..2990 mm`, `25 < θ < 70 mrad`, `r = 68..191 mm`) | `calorimeter` | `LUMIHits` |
| 11 | Silicon Luminosity Tracker *(1993+)* | `SLUM` | `3`-layer silicon strip tracker in front of each LUMI BGO array (`|z| = 2620..2680 mm`, `r = 66..190 mm`) | `tracker` | `SLUMHits` |
| 30 | Passive Support & `0.5 T` Magnet | `L3_Support` | Beryllium + stainless beam pipe (`BP`, `r = 53..55 mm`), Stainless Support Tube (`STUB`, `r = 2170..2225 mm`), octagonal aluminum solenoid coil & ~7,800 t iron yoke + magnet doors (`MAGN`, `r = 5930..7900 mm`, `|z| ≤ 6800 mm`) | passive | *(loads `0.50 T` solenoid once)* |

*(All `calorimeter` readouts use `<segmentation type="NoSegmentation"/>` so hit positions are stored in exact mm; all repeated crystals/modules/octants are built once and placed repeatedly for optimal DD4hep/Geant4 volume deduplication and runtime performance.)*

---

## 3. Phased Implementation Roadmap

### Phase 0 — Planning & Specification (**PR #19: `l3-planning`**, *this PR*)
- Document L3 source status (`SIL3` archival vs published NIM A engineering parameters), dual-track design, exact subdetector dimensions & materials, `0.5 T` solenoid, and 11-collection EDM4hep readout map in `l3/PLAN.md` and `l3/README.md`.

### Phase 1 — Parametric L3 Geometry Builder & Unit Tests (**PR #20: `l3-geometry-builder`**)
- Implement `l3/tools/l3geo2db/`:
  - `materials.py`: exact L3 materials & mixtures (Be, Si, $\text{Bi}_4\text{Ge}_3\text{O}_{12}$ BGO, depleted U-238, brass, stainless steel, Pb-scintillating fiber, Al coil, iron yoke, `CO2/iC4H10` TEC gas, `Ar/CO2` HCAL gas, `Ar/C2H6` muon gas, plastic scintillator, carbon-fiber alveoli, vacuum/air).
  - `subdetectors.py`: clean, overlap-free parametric builders for all 11 active subdetectors (`SMD`, `TEC`, `BGO` with all 7,680 barrel + 3,054 endcap pointing crystals, `EGAP`, `SCNT`, `HCAL` uranium/PWC barrel + endcaps, `MUFT`, `MUB` MI/MM/MO octants, `MUF` FI/FM/FO, `LUMI`, `SLUM`) and passive structures (`BP`, `STUB`, `MAGN`), supporting both **`l3_lep2`** (full 1996–2000 config) and **`l3_lep1`** (1990–1992 baseline) epochs.
  - `converter.py` & `cli.py`: writes & validates canonical LEPacy SQLite DB (`python3 -m l3geo2db build -o /tmp/l3_lep2.sqlite --epoch lep2 --validate`).
- Add self-contained unit tests (`l3/tests/test_l3geo2db.py`, automatically picked up by both CTest `lepacy_python_l3` and GitHub Actions pytest!).
- Verify full `l3_lep2` and `l3_lep1` DBs in C++ `lepacy_dd4hep_check --experiment l3 --expect-bz 0.5` (checking deduplication ratio, build time, origin node in beam vacuum, and `0.5 T` solenoid).

### Phase 2 — Compact XML, CTest & Full `ddsim` Validation (**PR #21: `l3-compact-ddsim`**)
- Author `l3/compact/L3.xml` with all 11 dedicated per-subdetector EDM4hep readouts + `L3_Support` (`0.5 T` solenoid).
- Add `l3/tools` & `LEPACY_L3_COMPACT` to `cmake/thislepacy.sh.in` and add self-contained CTest `lepacy_dd4hep_l3_e2e` (`cmake/run_l3_dd4hep_smoke.py`).
- Run full **`ddsim`** Geant4 simulation (`45 GeV` $\mu^-$ isotropic $4\pi$ + forward luminosity cone aimed at `LUMI`/`SLUM`) verifying `B(0,0,0) = 0.5000 T`, `B(4000,0,0) = 0.5000 T` (inside the muon spectrometer!), 0 fatal errors / 0 overlaps / 0 duplicate VolumeIDs, and real physical hits across **ALL 11/11** L3 EDM4hep hit collections.
- Update `l3/README.md` and top-level `README.md`, completing all **4/4 LEP detectors (ALEPH, DELPHI, L3, OPAL)** in LEPacy!
