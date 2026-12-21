"""Top-level ALEPH ADBSCONS + GALEPH -> LEPacy SQLite conversion pipeline.

Phase 1 (``aleph-bos-aggean``) implements:
- Base GEANT3 + ALEPH materials (``GMATE`` 1..16, ``ageome.F`` 17..27, ``agemat.F`` base alloys),
- Core ALEPH fiducial/subdetector envelopes (``ALEF``, ``CDET``, ``PASV``/``PASW``, ``ECEA``/``ECEB``)
  with dimensions computed from ADBSCONS (``BPG1``, ``VVOL``, ``IGEO``, ``COG1``),
- All four Tier-1 ``AGGEAN`` subdetectors:
  - ``BP``: Beam Pipe
  - ``VD``: Silicon Vertex Detector (LEP2 VDET-II ``agvf96`` & LEP1 VDET-I ``agvf92``)
  - ``IT``: Inner Tracking Chamber (ITC)
  - ``SI``: Silicon Luminosity Calorimeter (SCAL, ``agsi92``)
- ALEPH ``1.5 T`` uniform solenoid magnetic field (``ALFIEL = 15.0 kG``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from lepacy_db.models import Epoch, MagneticField

from .aggean import place_scal_92, place_vdet_faces_92, place_vdet_faces_96, run_aggean
from .bos_daf import AdbrEpoch, BosBankStore, BosDafFile
from .ecal import EcalVolumeSolver, build_ecal
from .geant3_builder import CM_TO_MM, Geant3Builder
from .hcal import build_hcal, read_hcal_params
from .lcal import build_lcal, read_lcal_bounds
from .muon import build_muon, compute_muon_limits
from .tpc_coil_quad import build_coil, build_quad, build_tpc, read_tpc_dimensions

DEFAULT_SUBSYSTEMS: tuple[str, ...] = ("BP", "VD", "IT", "TP", "EC", "LC", "SI", "CO", "QU", "HC", "MU")

# Fiducial envelope defaults matching standard GALEPH FIDU card (cm)
DEFAULT_ALRMAX_CM = 650.0
DEFAULT_ALZMAX_CM = 600.0
DEFAULT_ALFIEL_KG = 15.0  # 1.5 T


@dataclass
class ConversionStats:
    period: int = 0
    first_run: int = 0
    setup_codes: dict[str, int] = field(default_factory=dict)
    subsystems_built: list[str] = field(default_factory=list)
    vdet_faces_placed: int = 0
    scal_layers_placed: int = 0
    materials: int = 0
    tracking_media: int = 0
    solids: int = 0
    logical_volumes: int = 0
    placements: int = 0
    sensitive_volumes: int = 0
    magnetic_fields: int = 0


def _init_ageome_base_materials_and_media(g3: Geant3Builder) -> None:
    """Port of base materials (1..27 + AGEMAT), base tracking media (1..3), and base rotations (1..3)."""
    g3.gmate()

    # Materials 17..27 from gal309/geom/ageome.F
    g3.gsmate(17, "SILICON$", 28.09, 14.0, 2.33, 9.36, 10.0)
    g3.gsmate(18, "CARBON FIBER PLASTIC$", 12.0, 6.0, 1.97, 21.62, 43.8)
    g3.gsmixt(19, "ARGON GAS ", [39.95], [18.0], 0.00178, 1, [1.0])
    g3.gsmate(20, "INOX$", 55.15, 25.7, 8.0, 1.76, 17.1)
    g3.gsmate(21, "EPOXY$", 6.235, 3.395, 1.5, 34.5, 65.0)
    g3.gsmate(22, "BRASS$", 64.235, 29.38, 8.265, 1.544, 14.8)
    g3.gsmixt(23, "XENON GAS ", [131.3], [54.0], 0.00589, 1, [1.0])
    g3.gsmixt(24, "CO2 GAS   ", [12.011, 16.0], [6.0, 8.0], 0.001977, 2, [0.27289, 0.72711])
    # PVC (C2H3Cl? ageome.F DATA NPVC: -3, A=(12.011, 1.008, 35.453), Z=(6, 1, 17), W=(2, 3, 1), D=1.39)
    g3.gsmixt(25, "PVC$", [12.011, 1.008, 35.453], [6.0, 1.0, 17.0], 1.39, -3, [2.0, 3.0, 1.0])
    # MYLAR (C5H4O2): ageome.F DATA NMYL: -3, A=(12.011, 1.008, 15.999), Z=(6, 1, 8), W=(5, 4, 2), D=1.39
    g3.gsmixt(26, "MYLAR OR EQUI. GLUE$", [12.011, 1.008, 15.999], [6.0, 1.0, 8.0], 1.39, -3, [5.0, 4.0, 2.0])
    g3.gsmate(27, "G10 PC BOARD $", 15.48, 7.84, 1.7, 19.4, 53.0)

    # Core AGEMAT base materials referenced by ITC/ECAL (gal309/geom/agemat.F)
    g3.gsmixt(
        g3.iagmat + 1,
        "XE-CO2 GAS 80-20% $",
        [131.3, 12.01, 16.0],
        [54.0, 6.0, 8.0],
        0.005107,
        3,
        [0.9227, 0.0211, 0.0562],
    )
    g3.gsmixt(g3.iagmat + 1, "TIN  (Sn) ", [118.69], [50.0], 7.31, 1, [1.0])
    g3.gsmixt_materials(g3.iagmat + 1, "ECAL FLAT CABLES    $", [11, 25], [0.5025, 0.4975], 2.4)

    # Base air tracking media 1..3 (ageome.F)
    iagfld = 3 if g3.field_kg != 0.0 else 0
    iagfli = 1 if g3.field_kg != 0.0 else 0
    g3.gstmed(1, "AIR INSIDE FIELD$", 15, 0, iagfld, g3.field_kg, 60.0, 0.5, 0.1, 0.5, 1.0)
    g3.gstmed(2, "AIR OUTSIDE FIELD$", 15, 0, 0, g3.field_kg, 0.0, 0.5, 0.1, 0.1, 1.0)
    g3.gstmed(3, "AIR IN NON UNIFORM B$", 15, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)

    # Base rotation matrices 1..3 (ageome.F)
    g3.gsrotm(1, 90.0, 0.0, 90.0, 90.0, 0.0, 0.0)        # Identity
    g3.gsrotm(2, 90.0, 180.0, 90.0, 90.0, 180.0, 0.0)    # 180 deg about Y (Endcap A -> B)
    g3.gsrotm(3, 90.0, 180.0, 90.0, 270.0, 0.0, 0.0)     # 180 deg about Z (Right -> Left)


def _compute_aglim(
    store: BosBankStore,
    epoch: AdbrEpoch,
    *,
    alrmax: float = DEFAULT_ALRMAX_CM,
    alzmax: float = DEFAULT_ALZMAX_CM,
) -> tuple[dict[int, float], dict[int, float]]:
    """Compute ALEPH ``AGLIMR(1..9)`` and ``AGLIMZ(1..6)`` envelope bounds (cm) matching ``agchck.F``."""
    rlim: dict[int, float] = {i: 0.0 for i in range(1, 10)}
    zlim: dict[int, float] = {i: 0.0 for i in range(1, 7)}

    bp_st = epoch.setup("BP")
    kbp = store.algtdb("BPG1", bp_st)
    if kbp is not None:
        lbro = min(9 if bp_st >= 3 else 14, kbp.nrow)
        rmax = max(max(kbp.rtabl(i, 8), kbp.rtabl(i, 9)) for i in range(1, lbro + 1))
        zmax = min(alzmax, max(kbp.rtabl(i, 10) for i in range(1, lbro + 1)))
        rlim[1] = rlim[2] = rlim[3] = rmax
        zlim[2] = zlim[5] = zmax
        if bp_st >= 2 and kbp.nrow > lbro:
            rmax2 = max(max(kbp.rtabl(i, 8), kbp.rtabl(i, 9)) for i in range(lbro + 1, kbp.nrow + 1))
            zmax2 = min(alzmax, max(kbp.rtabl(i, 10) for i in range(lbro + 1, kbp.nrow + 1)))
            rlim[9] = rmax2
            zlim[2] = max(zlim[2], zmax2)
    else:
        rlim[1] = 5.5
        rlim[9] = 5.5
        zlim[5] = 240.0
        zlim[2] = 315.0

    # VDET outer bounds from VVOL('VDET')
    vd_st = epoch.setup("VD")
    vvol = store.algtdb("VVOL", vd_st)
    if vvol is not None:
        for i in range(1, vvol.nrow + 1):
            if vvol.chaint(i, 1).strip() == "VDET":
                rlim[2] = max(rlim[2], vvol.rtabl(i, 6))
                zlim[1] = max(zlim[1], vvol.rtabl(i, 7))
                break
    rlim[3] = max(rlim[3], rlim[2])
    rlim[5] = max(rlim[5], rlim[3])

    # ITC outer bounds from IGEO (and AGLIMZ(6) = row 4 col 11)
    it_st = epoch.setup("IT")
    igeo = store.algtdb("IGEO", it_st)
    if igeo is not None:
        for i in range(1, igeo.nrow + 1):
            rlim[3] = max(rlim[3], igeo.rtabl(i, 9))
            zlim[1] = max(zlim[1], igeo.rtabl(i, 11))
        if igeo.nrow >= 4:
            zlim[6] = igeo.rtabl(4, 11)
    rlim[5] = max(rlim[5], rlim[3])

    # TPC outer bounds from TCGD (exact agchck.F formula)
    tp_st = epoch.setup("TP")
    rtpcmn, rtpcmx, ztpcmx, drtpmn, drtpmx, dztpmx = read_tpc_dimensions(store, tp_st)
    rlim[3] = max(rlim[3], rtpcmn - drtpmn)
    zlim[1] = max(zlim[1], ztpcmx + dztpmx)
    rlim[5] = max(rlim[5], rtpcmx + drtpmx)

    # ECAL barrel & endcap bounds from EVOL/ELNF/ECRP (exact agchck.F formula)
    ec_st = epoch.setup("EC")
    ec_solver = EcalVolumeSolver(store, ec_st)
    if ec_solver.available:
        c_ee = ec_solver.corners("E external", 1)
        zlim[2] = max(zlim[2], c_ee[1][2])
        c_eb = ec_solver.corners("B external", 2)
        zlim[1] = max(zlim[1], abs(c_eb[1][2]))
        rlim[6] = max(rlim[5], abs(c_eb[5][1]))
        rlim[5] = max(rlim[5], abs(c_eb[1][1]))

    # LCAL bounds (agchck.F)
    lc_st = epoch.setup("LC")
    lc_bounds = read_lcal_bounds(store, lc_st)
    if lc_bounds is not None:
        lc_ri, lc_ro, lc_zmax = lc_bounds
        zlim[2] = max(zlim[2], lc_zmax)
        rlim[6] = max(rlim[6], lc_ri, lc_ro)

    # HCAL barrel & endcap bounds (agchck.F)
    hp = read_hcal_params(store, epoch.first_run)
    if hp is not None:
        rlim[4] = max(rlim[4], hp.hcrmin[1], hp.hcrmin[2])
        zlim[4] = max(zlim[2], hp.hczmax[1], hp.hczmax[2])
        zlim[2] = max(zlim[2], hp.hczmin[1])
        rlim[6] = max(rlim[6], hp.hcrmax[1])
        rlim[7] = max(rlim[7], hp.hcrmin[0])
        zlim[3] = max(zlim[3], hp.hczmax[0])
        rlim[8] = max(rlim[8], hp.hcrmax[0] / math.cos(math.pi / 12.0), rlim[7])

    # MUON middle-angle & endcap bounds (agchck.F)
    mu_rmin, mu_zin = compute_muon_limits(store, epoch.first_run, alrmax)
    if mu_rmin is not None:
        rlim[8] = max(rlim[8], mu_rmin)
    if mu_zin is not None:
        zlim[4] = max(zlim[4], mu_zin)

    # Coil inner/outer radius & half-length from COG1 (agchck.F)
    cog1 = store.algtdb("COG1", 1)
    if cog1 is not None and cog1.nrow >= 1:
        rlim[6] = max(rlim[6], cog1.rtabl(1, 8))
        rlim[7] = max(rlim[7], cog1.rtabl(1, 8) + cog1.rtabl(1, 9))
        zlim[3] = max(zlim[3], cog1.rtabl(1, 10) + cog1.rtabl(1, 11))
    else:
        rlim[6] = max(rlim[6], 248.0)
        rlim[7] = max(rlim[7], 292.0)
        zlim[3] = max(zlim[3], 350.0)

    # Quadrupole envelope outer radius AGLIMR(4) from QUG1 (agchck.F)
    qug1 = store.algtdb("QUG1", 1)
    if qug1 is not None:
        for i in range(1, qug1.nrow + 1):
            rlim[4] = max(rlim[4], qug1.rtabl(i, 9))
    if rlim[4] <= 0.0:
        rlim[4] = 28.0
    if rlim[8] <= rlim[7]:
        rlim[8] = max(rlim[7] + 180.0, 485.0)
    if zlim[4] <= zlim[3]:
        zlim[4] = max(zlim[3] + 120.0, 485.0)

    # Ensure ECEA/ECEB zmax covers SCAL + ECAL endcaps (nominal 315 cm if not exceeded by BPG1/ECAL)
    zlim[2] = max(zlim[2], 315.0)
    if zlim[5] <= zlim[1]:
        zlim[5] = zlim[1] + 10.0
    if zlim[2] <= zlim[5] + 0.01:
        zlim[2] = zlim[5] + 60.0
    if zlim[6] <= 0.0 or zlim[6] >= zlim[1]:
        zlim[6] = min(105.0, zlim[1] - 10.0)
    if rlim[9] <= 0.0:
        rlim[9] = rlim[1]

    return rlim, zlim


def convert_aleph_to_db(
    source: str | Path | BosBankStore,
    db_path: str | Path,
    *,
    period: int | None = None,
    run: int | None = None,
    tag: str | None = None,
    subsystems: Iterable[str] | None = None,
    field_tesla: float = 1.5,
) -> ConversionStats:
    """Convert ALEPH ADBSCONS (BOS DAF) Tier-1 geometry into a canonical LEPacy SQLite DB."""
    store: BosBankStore = source if isinstance(source, BosBankStore) else BosDafFile(source)
    epoch_meta = store.resolve_epoch(period=period, run=run)
    selected = (
        [s.strip().upper() for s in subsystems if s.strip()]
        if subsystems is not None
        else list(DEFAULT_SUBSYSTEMS)
    )
    sel_set = set(selected)

    g3 = Geant3Builder(field_kg=field_tesla * 10.0)
    _init_ageome_base_materials_and_media(g3)
    rlim, zlim = _compute_aglim(store, epoch_meta)

    bp_st = epoch_meta.setup("BP")
    vd_st = epoch_meta.setup("VD")
    it_st = epoch_meta.setup("IT")
    tp_st = epoch_meta.setup("TP")
    ec_st = epoch_meta.setup("EC")
    lc_st = epoch_meta.setup("LC")
    si_st = epoch_meta.setup("SI")
    hc_st = epoch_meta.setup("HC")
    mu_st = epoch_meta.setup("MU")

    # 1. Top-level fiducial envelope ALEF
    g3.gsvolu("ALEF", "TUBE", 1, [0.0, DEFAULT_ALRMAX_CM, DEFAULT_ALZMAX_CM], subsystem="ALEF")

    # 2. Central Detector envelope CDET + passive end regions PASV/PASW (ageome.F)
    iagfld = 3 if g3.field_kg != 0.0 else 0
    if any(s in sel_set for s in ("BP", "VD", "IT", "TP")):
        med_cdet = g3.gstmed(g3.iagmed + 1, "CENTRAL DET.REGION$", 15, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
        g3.gsvolu("CDET", "TUBE", med_cdet, [rlim[1], rlim[5], zlim[1]], subsystem="ALEF")
        g3.gspos("CDET", 1, "ALEF", 0.0, 0.0, 0.0, 0, "ONLY")
        if bp_st >= 2 and zlim[1] > zlim[6] and rlim[3] > rlim[1]:
            dz_pas = 0.5 * (zlim[1] - zlim[6])
            z_pas = zlim[1] - dz_pas
            g3.gsvolu("PASV", "TUBE", med_cdet, [rlim[1], rlim[3], dz_pas], subsystem="ALEF")
            g3.gspos("PASV", 1, "CDET", 0.0, 0.0, z_pas, 0, "ONLY")
            if bp_st == 2:
                g3.gspos("PASV", 2, "CDET", 0.0, 0.0, -z_pas, 2, "ONLY")
            else:
                g3.gsvolu("PASW", "TUBE", med_cdet, [rlim[1], rlim[3], dz_pas], subsystem="ALEF")
                g3.gspos("PASW", 1, "CDET", 0.0, 0.0, -z_pas, 2, "ONLY")

    stats = ConversionStats(
        period=epoch_meta.period,
        first_run=epoch_meta.first_run,
        setup_codes=dict(epoch_meta.setup_codes),
    )

    # 3. Beam Pipe (BP) — must run before VD/IT because BMIX defines GLASS FIBER used by IT
    if "BP" in sel_set and bp_st > 0:
        run_aggean(store, g3, "BP", bp_st, is_sensitive_det=False)
        stats.subsystems_built.append("BP")

    # 4. VDET (VD) — must run before IT/SI because VMIX defines KAPTON/CERAMIC CON used by IT/SI
    if "VD" in sel_set and vd_st >= 3:
        vd_banks = run_aggean(store, g3, "VD", vd_st, is_sensitive_det=True)
        vvol = vd_banks["VOL"]
        vpos = vd_banks["POS"]
        if vvol is not None and vpos is not None:
            if vd_st < 8:
                stats.vdet_faces_placed = place_vdet_faces_92(store, g3, vd_st, vpos)
                g3.mark_sensitive("VDWS", "tracker")
            else:
                stats.vdet_faces_placed = place_vdet_faces_96(store, g3, vd_st, vvol, vpos)
                g3.mark_sensitive("VWSS", "tracker")
        stats.subsystems_built.append("VD")

    # 5. ITC (IT)
    if "IT" in sel_set and it_st > 0:
        run_aggean(store, g3, "IT", it_st, is_sensitive_det=True)
        g3.mark_sensitive("ITC", "tracker")
        stats.subsystems_built.append("IT")

    # 6. TPC (TP)
    if "TP" in sel_set and tp_st > 0:
        build_tpc(store, g3, tp_st, rlim, zlim)
        stats.subsystems_built.append("TP")

    # 7. ECAL Endcap envelopes ECEA/ECEB (shared by ECAL, LCAL, SATR, SCAL)
    if any(s in sel_set for s in ("EC", "LC", "SA", "SI")):
        med_eec = g3.gstmed(g3.iagmed + 1, "EC ENDCAP REGION$", 15, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
        if bp_st >= 2:
            pcon_par = [
                0.0, 360.0, 4.0,
                zlim[1], rlim[1], rlim[6],
                zlim[5], rlim[1], rlim[6],
                zlim[5] + 0.001, rlim[9], rlim[6],
                zlim[2], rlim[9], rlim[6],
            ]
        else:
            pcon_par = [
                0.0, 360.0, 2.0,
                zlim[1], rlim[1], rlim[6],
                zlim[2], rlim[1], rlim[6],
            ]
        g3.gsvolu("ECEA", "PCON", med_eec, pcon_par, subsystem="ALEF")
        g3.gsvolu("ECEB", "PCON", med_eec, pcon_par, subsystem="ALEF")
        g3.gspos("ECEA", 1, "ALEF", 0.0, 0.0, 0.0, 1, "ONLY")
        g3.gspos("ECEB", 1, "ALEF", 0.0, 0.0, 0.0, 2, "ONLY")

    # 8. ECAL (EC: barrel + endcap + passive cables/feet/electronics)
    if "EC" in sel_set and ec_st > 0:
        if build_ecal(store, g3, ec_st, rlim, zlim, alrmax=DEFAULT_ALRMAX_CM, alzmax=DEFAULT_ALZMAX_CM) is not None:
            stats.subsystems_built.append("EC")

    # 9. LCAL (LC: luminosity calorimeter inside ECEA/ECEB)
    if "LC" in sel_set and lc_st > 0:
        if build_lcal(store, g3, lc_st, epoch_meta.first_run, epoch_meta.period, rlim):
            stats.subsystems_built.append("LC")

    # 10. SCAL (SI: silicon luminosity calorimeter inside ECEA/ECEB)
    if "SI" in sel_set and si_st > 0:
        run_aggean(store, g3, "SI", si_st, is_sensitive_det=True)
        stats.scal_layers_placed = place_scal_92(store, g3, epoch_meta.first_run)
        g3.mark_sensitive("SSIL", "calorimeter")
        stats.subsystems_built.append("SI")

    # 11. Superconducting Solenoid Coil (CO)
    if "CO" in sel_set:
        build_coil(store, g3, rlim, zlim)
        if "COIL" in g3.volumes:
            stats.subsystems_built.append("CO")

    # 12. Forward / Backward Low-Beta Quadrupoles (QU)
    if "QU" in sel_set:
        build_quad(store, g3, rlim, zlim, DEFAULT_ALZMAX_CM)
        if "QUEA" in g3.volumes:
            stats.subsystems_built.append("QU")

    # 13. Hadron Calorimeter (HC: barrel + endcaps, must precede MUON so HBAR exists for MUB1)
    if "HC" in sel_set and hc_st > 0:
        if build_hcal(store, g3, epoch_meta.first_run, rlim, zlim) is not None:
            stats.subsystems_built.append("HC")

    # 14. Muon Chambers (MU: barrel MUB1/2, middle-angle MUM1/2, endcap MUC1/2)
    if "MU" in sel_set and mu_st > 0:
        if build_muon(
            store, g3, epoch_meta.first_run, rlim, zlim, alrmax=DEFAULT_ALRMAX_CM, alzmax=DEFAULT_ALZMAX_CM
        ):
            stats.subsystems_built.append("MU")

    # 7. Export to canonical LEPacy SQLite with ALEPH 1.5 T solenoid field
    # Solenoid radius from COG1 row 2 (264.7 cm = 2647 mm) and half-length ~ 317.5 cm
    solenoid_r_mm = 2647.0
    solenoid_z_mm = 3175.0
    cog1 = store.algtdb("COG1", 1)
    if cog1 is not None and cog1.nrow >= 2:
        solenoid_r_mm = cog1.rtabl(2, 8) * CM_TO_MM
    if cog1 is not None and cog1.nrow >= 1:
        solenoid_z_mm = max(solenoid_z_mm, (cog1.rtabl(1, 10) + cog1.rtabl(1, 11)) * CM_TO_MM)

    eff_tag = tag or f"aleph_{epoch_meta.period}"
    epoch_obj = Epoch(
        experiment="aleph",
        tag=eff_tag,
        run_min=epoch_meta.first_run,
        setup_codes=dict(epoch_meta.setup_codes),
        source_info=str(source.path.name if isinstance(source, BosDafFile) else "in_memory_bos"),
        description=(
            f"ALEPH ADBSCONS period {epoch_meta.period} (first run {epoch_meta.first_run}), "
            f"subsystems: {','.join(stats.subsystems_built)}"
        ),
    )

    mfields = [
        MagneticField(
            name="ALEPH_solenoid",
            field_type="solenoid_uniform",
            bx=0.0,
            by=0.0,
            bz=field_tesla,
            r_max_mm=solenoid_r_mm,
            z_min_mm=-solenoid_z_mm,
            z_max_mm=solenoid_z_mm,
            params={"source": "ALFIEL = 15.0 kG = 1.5 T (COG1)"},
        )
    ]

    counts = g3.export_to_db(db_path, epoch_obj, root_volume="ALEF", magnetic_fields=mfields)
    stats.materials = counts["materials"]
    stats.tracking_media = counts["tracking_media"]
    stats.solids = counts["solids"]
    stats.logical_volumes = counts["logical_volumes"]
    stats.placements = counts["placements"]
    stats.sensitive_volumes = counts["sensitive_volumes"]
    stats.magnetic_fields = counts["magnetic_fields"]
    return stats
