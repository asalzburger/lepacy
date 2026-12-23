# LEPacy Geant3 vs Geant4 Validation Campaign Plan (`lepacy/validation`)

Now that all four LEP detectors (**ALEPH**, **DELPHI**, **L3**, **OPAL**) build cleanly from their canonical LEPacy SQLite databases and simulate end-to-end in **DD4hep / Geant4 (`ddsim`)**, this campaign performs a rigorous, subdetector-resolved **field-free (`B = 0`)** cross-validation between **legacy GEANT 3.21 / DELSIM** and **DD4hep / Geant4**:

1. **Campaign (a) — Detector Material Budget (`G3` vs `G4`, `B = 0`):** subdetector-resolved geometric path length ($\Delta s$), radiation length fraction ($X/X_0$), and nuclear interaction length fraction ($\lambda/\lambda_I$) vs polar angle $\theta$ (and $\eta$) and in 2D $(\theta, \phi)$.
2. **Campaign (b) — Sensitive Hit Positions (`G3` vs `G4`, `B = 0`):** subdetector-resolved 1-to-1 geometric crossing residuals ($\Delta r, \Delta z, r\Delta\phi, |\Delta\vec{x}|$) and full EDM4hep `ddsim` MIP hit-map validation.

---

## 1. Local Ground-Truth Engine Inventory

Auditing the locally mounted CVMFS/EOS archives and Spack environment yields a concrete, reproducible execution matrix for every experiment:

| Detector | Geant4 / DD4hep Target (`B = 0`) | Legacy Geant3 / Reference Baseline (`B = 0`) | Execution Host |
|---|---|---|---|
| **OPAL** *(Pilot #1)* | `experiments/opal/compact/OPAL.xml` (`17` readouts) | **Authentic GOPAL GEANT 3.21** — `/cvmfs/opal.cern.ch/db/fullg142.fxinit` loaded directly via `GOPEN`/`GGET('INIT')` in native Apple Silicon CERNLIB `libgeant321.a` (`/cvmfs/delphi.cern.ch/releases/darwin-15-arm64/v16082025/cern/pro/lib/libgeant321.a`) | Native macOS `arm64` (zero Docker!) |
| **DELPHI** | `experiments/delphi/compact/DELPHI.xml` (`20` readouts) | **Dual baseline:** (1) Native Apple Silicon **DELSIM** (`simrun36` at `/cvmfs/delphi.cern.ch/.../simana/va0u/bin/simrun36`, bespoke Fortran engine) + (2) Shared SQLite → native `libgeant321.a` GEANT 3.21 cross-check | Native macOS `arm64` |
| **ALEPH** | `experiments/aleph/compact/ALEPH.xml` (`8` readouts) | **Authentic GALEPH GEANT 3.21** (`gal309.3` at `/cvmfs/aleph.cern.ch/i386_redhat42/gal/gal309.3` in 32-bit x86 container to run or export `GSAVE('INIT')` → native Apple Silicon `libgeant321.a`) | Docker `linux/386` → Native `arm64` |
| **L3** | `experiments/l3/compact/L3.xml` (`11` readouts) | Shared **SQLite → native `libgeant321.a`** GEANT 3.21 driver on live EOS `l3_1999.sqlite` + published **L3 NIM A 289/340** material-budget reference curves *(no `SIL3` binary on EOS)* | Native macOS `arm64` |

*(Zero modifications to production compact XMLs: `B = 0` is enforced strictly at runtime via a DDG4 / `ddsim` steering override on the G4 side and `IFIELD = 0` / zeroed field card on the G3/DELSIM side.)*

---

## 2. Common Field-Free (`B = 0`) Validation Protocol

Both (a) and (b) execute against the **exact same deterministic ray table** `rays.csv` (`ray_id, theta_rad, phi_rad, ux, uy, uz`) originating at the IP `(0, 0, 0)` with **`B = 0`**, enabling exact **1-to-1 point-by-point comparisons** without Monte Carlo statistical jitter.

### 2.1 Part (a) — Subdetector-Resolved Material Budget (`B = 0`)
- **Probe:** Neutral non-interacting **geantinos** (`G3: IPART = 48`, `G4: geantino`) stepped from `(0, 0, 0)` out to `(R_max, |Z|_max)` of each experiment.
- **Standard Ray Grids:**
  - **1D Polar Profile (`grid_1d`):** `180` polar bins spanning $\theta \in [1^\circ, 179^\circ]$ (step $1^\circ$, also plotted vs $|\eta|$), averaged over `36` fixed azimuthal angles $\phi_j = (j + 0.5) \cdot 2\pi / 36$ (offset by half a bin to avoid landing exactly on sector/octant boundary planes). Total: `6,480` deterministic rays per detector.
  - **2D Acceptance Map (`grid_2d`):** `180 × 72` $(\theta, \phi)$ grid (`12,960` rays) to expose azimuthal cracks, support rails, cryostat ribs, and any reflection/rotation asymmetries.
- **Accumulated Quantities per Step (tagged by canonical LEPacy subdetector code):**
  1. `path_mm` ($\Delta s$) — pure geometric traversal check, separating solid/placement bugs from material-formula differences.
  2. `x0_frac` ($\Delta s / X_0$) — radiation-length budget, exposing density/mixture discrepancies as well as expected G3 Tsai vs G4 NIST/PDG $X_0$ table differences.
  3. `l0_frac` ($\Delta s / \lambda_I$) — nuclear interaction-length budget across calorimeters, coil, and iron return yokes.
- **Canonical Output Schema (`material_<engine>.csv.gz`):**
  ```text
  ray_id,theta_rad,phi_rad,subdetector,path_mm,x0_frac,l0_frac
  ```

### 2.2 Part (b) — Subdetector-Resolved Hit Positions (`B = 0`)
Two complementary tiers on the same field-free straight tracks:

1. **Mode B1 — Exact Geometric Sensitive-Crossing Residuals (Geantino / ChargedGeantino, `B = 0`, `2,000` deterministic rays):**
   - Zero multiple scattering, zero bremsstrahlung, zero $\delta$-rays → deterministic 1-to-1 pairing between G3 and G4 sensitive-volume intersections along each ray.
   - Records per sensitive crossing:
     ```text
     ray_id,theta_rad,phi_rad,subdetector,vol_name,copy_no,x_in_mm,y_in_mm,z_in_mm,x_mid_mm,y_mid_mm,z_mid_mm,x_out_mm,y_out_mm,z_out_mm,step_mm
     ```
   - Matches G3 and G4 crossings per `(ray_id, subdetector)` ordered by path parameter $s = \vec{x}_{\text{mid}} \cdot \hat{u}$ and computes:
     - Coordinate residuals: $\Delta x, \Delta y, \Delta z, \Delta r, r\Delta\phi, \Delta s, |\Delta\vec{x}|$ (mm)
     - **Matching efficiency** (`N_matched / N_G3` and `N_unmatched_G4 / N_G4`) per subdetector — immediately flags swapped $\pm z$ endcaps, flipped $\phi$, shifted modules, or missing sensitive tags.
2. **Mode B2 — Full EDM4hep MIP Readout Validation (`45 GeV` $\mu^-$ at `B = 0`, `1,000` identical seed rays):**
   - Runs full **`ddsim`** (`B = 0` steering) writing genuine **EDM4hep `SimTrackerHit` & `SimCalorimeterHit`** collections against G3 (`IPART = 6`, `45 GeV` $\mu^-$, `B = 0`).
   - Validates the complete DD4hep sensitive-detector, VolumeID, CellID, and EDM4hep hit-position pipeline, comparing $(r, z)$ and $(x, y)$ hit maps, radial/axial hit profiles, and transverse distance $d_\perp$ from the straight truth ray.

---

## 3. Standardized Plotting & Quantitative Scorecard Suite

All plots are produced by a single shared Python plotting package (`validation/tools/lepacy_val/`, using **`matplotlib`** + **`numpy`**) so all four detectors share identical visual styling, color palettes, residual panels, and machine-readable scorecards (`scorecard.json` + Markdown report).

### Part (a) — Material Budget Plots (per detector)
1. **`<det>_material_x0_stacked.png/.pdf` & `<det>_material_l0_stacked.png/.pdf`:**
   - Top panel: stacked G4 subdetector contributions ($X/X_0(\theta)$ and $\lambda/\lambda_I(\theta)$) with G3 total overlaid as bold black markers.
   - Bottom panel: relative difference `(G4 − G3) / G3 (%)` with $\pm 2\%$ tolerance band.
2. **`<det>_material_subdet_grid.png/.pdf`:**
   - Small-multiples grid with one dedicated G3-vs-G4 panel per subdetector (`path_mm` and `X/X0`), ensuring thin inner trackers (`VD`/`VDET`/`SI`/`SMD`) are audited at full dynamic range rather than hidden behind calorimeters.
3. **`<det>_material_2d_residual.png/.pdf`:**
   - 2D $(\theta, \phi)$ heatmap of $(X/X_0)_{\text{G4}} - (X/X_0)_{\text{G3}}$ to localize azimuthal/polar discrepancies immediately.
4. **`lep_ring_material_summary.png/.pdf`:**
   - Cross-experiment 4-detector comparison (ALEPH, DELPHI, L3, OPAL) at barrel ($\theta = 90^\circ$) and endcap ($\theta = 25^\circ$).

### Part (b) — Hit Position Plots (per detector)
1. **`<det>_hits_rz_xy_overlay.png/.pdf`:**
   - Full-detector $(r, z)$ and barrel $(x, y)$ sensitive-hit X-rays (G3 vs G4 side-by-side / overlaid, color-coded by subdetector).
2. **`<det>_hits_residuals_grid.png/.pdf`:**
   - Per-subdetector 1D histograms of $\Delta r$, $\Delta z$, $r\Delta\phi$, and $|\Delta\vec{x}|$, annotated with median, RMS, 99th percentile, and matched-hit efficiency (%).
3. **`<det>_hits_residuals_vs_angle.png/.pdf`:**
   - $|\Delta\vec{x}|$ vs $\theta$ and vs $\phi$ per subdetector to spot tilts, reflection signs, or sector offsets.
4. **`<det>_scorecard.md` & `scorecard.json`:**
   - Per-subdetector pass/warn/fail table against quantitative acceptance thresholds:

| Metric | PASS | WARN | FAIL (Investigate & Fix) |
|---|---|---|---|
| Subdetector path length $|\Delta s / s|$ | `< 0.5%` | `0.5% – 2.0%` | `> 2.0%` |
| Subdetector material $|\Delta (X/X_0) / (X/X_0)|$ | `< 2.0%` | `2.0% – 5.0%` | `> 5.0%` *(G3 Tsai vs G4 PDG delta noted)* |
| Mode B1 median hit residual $|\Delta\vec{x}|_{50}$ | `< 0.10 mm` | `0.10 – 1.0 mm` | `> 1.0 mm` |
| Mode B1 hit-matching efficiency | `> 99.5%` | `98.0% – 99.5%` | `< 98.0%` |

*(Any genuine geometry discrepancy uncovered by the validation campaign will be traced back to the detector converter / `common/dd4hep/` and fixed with a regression test!)*

---

## 4. Phased Implementation Roadmap

| PR | Branch | Deliverables |
|---|---|---|
| **PR #24** | `validation-plan` *(this PR)* | Lock `validation/PLAN.md` and `validation/README.md` with common ray/output schemas, tolerances, and plotting spec. |
| **PR #25** | `validation-framework-opal` | Build shared `validation/tools/lepacy_val/` (deterministic ray generator, field-free G4 runner on DD4hep/DDG4/`ddsim`, residual matcher, `matplotlib` plotter, self-contained unit tests) + native Apple Silicon `libgeant321.a` driver (`validation/g3/`), **executed end-to-end on OPAL (`fullg142.fxinit` authentic GEANT 3.21 vs `OPAL.xml` Geant4)**! |
| **PR #26** | `validation-delphi` | Run DELPHI material & hit validation (`DELSIM` `simrun36` + `libgeant321.a` vs `DELPHI.xml` Geant4), publish plots & scorecard, fix any geometry discrepancies discovered. |
| **PR #27** | `validation-aleph` | Run ALEPH material & hit validation (`GALEPH` `gal309.3` / `GSAVE('INIT')` in GEANT 3.21 vs `ALEPH.xml` Geant4), publish plots & scorecard, fix any discrepancies. |
| **PR #28** | `validation-l3-summary` | Run L3 material & hit validation (SQLite → `libgeant321.a` vs `L3.xml` Geant4 + NIM A benchmark overlay) + **4-Detector LEP Ring Validation Report**. |
