"""Faithful Python port of ALEPH HCAL geometry (``gal309/geom/aghcal.F`` + ``agecpm.F(2)``).

Reads HCAL parameters from ADBSCONS BOS banks (``HCAL``, ``HBGE``, ``HEGE``,
``HBAR``, ``HEND``, ``HBDE``, ``HCOS``, ``PMG1``) and constructs:
- Barrel ``HCBL`` -> ``HBAL`` -> 12 ``HBAR`` sectors -> 24 ``HBMO``/``HBME``
  trapezoidal iron/streamer-tube modules, cable notches ``HBN1``/``HBN2``, and
  23 sensitive streamer-tube layers (``HBLA``, ``HBL1``, ``HBL2``).
- Endcaps ``HCEA``/``HCEB`` -> ``HCPA``/``HCPB`` -> 6 ``HCMA``/``HCMB`` sectors ->
  ``HCMO``/``HCME`` + 22 sensitive ``HCLA`` polycone layers (7 inner + 15 outer).
- Passive electronics/cables ``EPBX``/``ETCB``/``EICB``/``EPCB`` above the
  inner endcaps (``agecpm.F`` ``IFL = 2``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .bos_daf import BosBankStore
from .geant3_builder import Geant3Builder

RADEG = 180.0 / math.pi
LHCNL = 23
LPHCBM = 24
LPHCES = 6


@dataclass
class HcalParams:
    hctuth: float   # tube gap thickness (2.2 cm)
    hcirth: float   # iron plate thickness (5.0 cm)
    hclsla: float   # last iron plate thickness (10.0 cm)
    hcsmth: float   # sampling thickness (7.2 cm)
    hstrea: float   # streamer tube thickness (1.4 cm)
    hcrmin: tuple[float, float, float]   # barrel, endcap inner, endcap outer
    hcrmax: tuple[float, float, float]
    hczmin: tuple[float, float, float]
    hczmax: tuple[float, float, float]
    hfspbl: float   # first iron plate thickness in barrel (0.5 cm)
    hfsrbl: float   # radius of first barrel layer (298.9 cm)
    hcphof: float   # barrel phi offset (rad)
    nhcinl: int     # inner endcap layers (7)
    nhcoul: int     # outer endcap layers (15)
    hcltno: tuple[float, float, float]   # notch lengths (cm)
    hcwino: tuple[float, float, float]   # notch widths (cm)
    hclara: list[float]  # 23 barrel layer radii
    hclawi: list[float]  # 23 barrel layer widths


def read_hcal_params(store: BosBankStore, run_number: int) -> HcalParams | None:
    """Read HCAL geometry constants from ``HCAL``, ``HBGE``, ``HEGE``, ``HEND``, ``HBDE``, ``HCOS``."""
    hcal = store.algtdb("HCAL", max(1, run_number))
    hbge = store.algtdb("HBGE", max(1, run_number))
    hege = store.algtdb("HEGE", max(1, run_number))
    hend = store.algtdb("HEND", max(1, run_number))
    hbde = store.algtdb("HBDE", max(1, run_number))
    if any(b is None for b in (hcal, hbge, hege, hend, hbde)):
        return None
    assert hcal is not None and hbge is not None and hege is not None and hend is not None and hbde is not None

    hctuth = hcal.rtabl(1, 11)
    hcirth = hcal.rtabl(1, 12)
    hclsla = hcal.rtabl(1, 13)
    hcsmth = hctuth + hcirth

    hcos = store.algtdb("HCOS", max(1, run_number))
    hstrea = hcos.rtabl(1, 2) if (hcos is not None and hcos.nrow >= 1 and hcos.rtabl(1, 2) > 0.0) else 1.4

    hcrmin = (hbge.rtabl(1, 4), hege.rtabl(1, 8), hege.rtabl(1, 9))
    hcrmax = (hbge.rtabl(1, 5), hege.rtabl(1, 10), hege.rtabl(1, 11))
    hczmin = (0.0, hege.rtabl(1, 4), hege.rtabl(1, 5))
    hczmax = (hbge.rtabl(1, 6), hege.rtabl(1, 6), hege.rtabl(1, 7))
    hfspbl = hbge.rtabl(1, 7)
    hfsrbl = hbge.rtabl(1, 8)
    hcphof = hbge.rtabl(1, 9)

    nhcinl = hend.itabl(1, 16)
    nhcoul = hend.itabl(1, 17)

    hcltno = (hbde.rtabl(1, 4), hbde.rtabl(1, 6), hbde.rtabl(1, 8))
    hcwino = (hbde.rtabl(1, 5), hbde.rtabl(1, 7), hbde.rtabl(1, 9))

    tan15 = math.tan(math.pi / 12.0)
    hclara = [hfsrbl + j * hcsmth for j in range(LHCNL)]
    hclawi = [r * tan15 for r in hclara]

    return HcalParams(
        hctuth=hctuth,
        hcirth=hcirth,
        hclsla=hclsla,
        hcsmth=hcsmth,
        hstrea=hstrea,
        hcrmin=hcrmin,
        hcrmax=hcrmax,
        hczmin=hczmin,
        hczmax=hczmax,
        hfspbl=hfspbl,
        hfsrbl=hfsrbl,
        hcphof=hcphof,
        nhcinl=nhcinl,
        nhcoul=nhcoul,
        hcltno=hcltno,
        hcwino=hcwino,
        hclara=hclara,
        hclawi=hclawi,
    )


def build_hcal(
    store: BosBankStore,
    g3: Geant3Builder,
    run_number: int,
    rlim: dict[int, float],
    zlim: dict[int, float],
) -> HcalParams | None:
    """Exact port of ``gal309/geom/aghcal.F`` (+ ``ageome.F`` HCAL envelopes + ``agecpm.F(2)``)."""
    hp = read_hcal_params(store, run_number)
    if hp is None:
        return None

    iagfli = 1 if g3.field_kg != 0.0 else 0

    # Overall HCAL envelopes HCBL, HCEA, HCEB inside ALEF (ageome.F)
    med_hcbl_env = g3.gstmed(g3.iagmed + 1, "HADRON BL  REGION$", 15, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("HCBL", "TUBE", med_hcbl_env, [rlim[7], rlim[8], zlim[3]], subsystem="HC")
    g3.gspos("HCBL", 1, "ALEF", 0.0, 0.0, 0.0, 0, "ONLY")

    med_hcec_env = g3.gstmed(
        g3.iagmed + 1, "HADRON EC  REGION$", 15, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    pcon_hce = [
        0.0, 360.0, 4.0,
        zlim[2], rlim[4], rlim[6],
        zlim[3] - 0.001, rlim[4], rlim[6],
        zlim[3], rlim[4], rlim[8],
        zlim[4], rlim[4], rlim[8],
    ]
    g3.gsvolu("HCEA", "PCON", med_hcec_env, pcon_hce, subsystem="HC")
    g3.gsvolu("HCEB", "PCON", med_hcec_env, pcon_hce, subsystem="HC")
    g3.gspos("HCEA", 1, "ALEF", 0.0, 0.0, 0.0, 1, "ONLY")
    g3.gspos("HCEB", 1, "ALEF", 0.0, 0.0, 0.0, 2, "ONLY")

    # Materials from aghcal.F
    imall, imcar, imarg, imco2, imhrg = 9, 6, 19, 24, 15
    impvc, immyl, imcop, img10 = 25, 26, 11, 27

    imiso = g3.gsmixt(g3.iagmat + 1, "HCAL ISOBUTANE$", [12.01, 1.01], [6.0, 1.0], 0.00267, 2, [0.826, 0.174])
    imiro = g3.gsmate(g3.iagmat + 1, "HCAL IRON $", 55.847, 26.0, 7.87, 1.76, 17.1)
    imnic = g3.gsmate(g3.iagmat + 1, "HCAL NICHEL$", 58.69, 28.0, 8.91, 1.46, 15.3)
    imman = g3.gsmate(g3.iagmat + 1, "HCAL MANGANE$", 54.94, 25.0, 7.43, 2.01, 17.9)
    imfos = g3.gsmate(g3.iagmat + 1, "HCAL FOS $", 30.97, 15.0, 1.82, 11.8, 60.4)
    imsul = g3.gsmate(g3.iagmat + 1, "HCAL Solfo $", 32.07, 16.0, 2.07, 9.55, 53.7)

    def mix_t(name: str, mids: list[int], thicks: list[float]) -> int:
        _, _, ww, dens = g3.agmix(mids, thicks)
        return g3.gsmixt_materials(g3.iagmat + 1, name, mids, ww, dens)

    ima37 = mix_t(
        "HCAL A37 MIXTURE$",
        [imiro, imcar, imfos, imsul, imnic, imman],
        [0.9888, 0.0020, 0.0007, 0.0005, 0.005, 0.003],
    )
    imgas = mix_t("HCAL GAS MIXTURE$", [imiso, imarg, imco2], [0.30, 0.225, 0.475])
    immix = mix_t("HCAL MIXTURE MATE", [immyl, imcop, img10, impvc, imall], [0.02, 0.01, 0.1, 0.4, 0.02])
    imhse = mix_t("HCAL SENS. MATERIAL$", [immix, imgas], [0.55, 0.90])

    airgp = 0.75
    imhav = mix_t(
        "HCBL PASSIVE MATERIAL$",
        [imhrg, ima37],
        [LHCNL * airgp, (LHCNL - 1) * hp.hcirth + hp.hfspbl],
    )
    imhac = mix_t(
        "HCAP AVERAGE MATTER$",
        [imhrg, ima37],
        [(LHCNL - 1) * airgp, (LHCNL - 1) * hp.hcirth],
    )

    # Tracking media
    imhsn = g3.gstmed(g3.iagmed + 1, "HCAL HSTREAMER TUBES$", imhse, 1, 0, g3.field_kg, 1.0, 0.1, 0.2, 0.1, 0.1)
    imhbl = g3.gstmed(g3.iagmed + 1, "HCBL NON SENSITIVE$", imhav, 0, iagfli, g3.field_kg, 1.0, 0.1, 0.2, 0.1, 0.1)
    imedi = g3.gstmed(
        g3.iagmed + 1, "LAST IRON PLATE MEDIUM$", imiro, 0, iagfli, g3.field_kg, 1.0, 0.1, 0.2, 0.1, 1.0
    )
    imhns = g3.gstmed(g3.iagmed + 1, "HCAL CALO VOLUME$", imhrg, 0, 0, g3.field_kg, 0.0, 0.5, 0.1, 0.1, 1.0)
    try:
        ipmtca = g3.find_material("TPC CABLES AVERAGE")
    except KeyError:
        ipmtca = g3.gsmixt_materials(g3.iagmat + 1, "TPC CABLES AVERAGE$", [11, 25], [0.3092, 0.6908], 1.395)
    inotch = g3.gstmed(g3.iagmed + 1, "CABLES IN NOTCHES $", ipmtca, 0, iagfli, g3.field_kg, 1.0, 0.1, 0.2, 0.1, 0.1)
    imhen = g3.gstmed(g3.iagmed + 1, "HCAP NON SENSITIVE$", imhac, 0, iagfli, g3.field_kg, 1.0, 0.1, 0.2, 0.1, 0.1)

    # ------------------------------------------------------------------
    # HCAL BARREL (12 sectors x 2 modules = 24 modules)
    # ------------------------------------------------------------------
    lhsec = LPHCBM // 2  # 12
    dphi = 2.0 * math.pi / lhsec
    cosx = math.cos(0.5 * dphi)
    tphb2 = math.tan(0.5 * dphi)

    h1 = 0.5 * (hp.hcrmax[0] - hp.hclsla - hp.hcrmin[0])
    bl1 = 0.5 * hp.hcrmin[0] * tphb2
    tl1 = 0.5 * (hp.hcrmax[0] - hp.hclsla) * tphb2
    xmid = 0.5 * (bl1 + tl1)
    ymid = h1
    g3.gsvolu("HBMO", "TRAP", imhbl, [hp.hczmax[0], 0.0, 0.0, h1, bl1, tl1, 7.5, h1, bl1, tl1, 7.5], subsystem="HC")

    g3.gsvolu("HBAL", "TUBE", imhns, [hp.hcrmin[0], rlim[8], hp.hczmax[0]], subsystem="HC")
    g3.gspos("HBAL", 1, "HCBL", 0.0, 0.0, 0.0, 0, "ONLY")
    phiof = (hp.hcphof - 0.5 * dphi) * RADEG
    g3.gsdvn2("HBAR", "HBAL", lhsec, 2, phiof, imhns, subsystem="HC")

    # Last iron plate HBME
    h1_2 = 0.5 * hp.hclsla
    bl1_2 = 0.5 * (hp.hcrmax[0] - hp.hclsla) * tphb2
    tl1_2 = 0.5 * hp.hcrmax[0] * tphb2
    xmid2 = 0.5 * (bl1_2 + tl1_2)
    ymid2 = h1_2
    g3.gsvolu(
        "HBME", "TRAP", imedi, [hp.hczmax[0], 0.0, 0.0, h1_2, bl1_2, tl1_2, 7.5, h1_2, bl1_2, tl1_2, 7.5], subsystem="HC"
    )

    x_m = 0.5 * (hp.hcrmin[0] + hp.hcrmax[0] - hp.hclsla)
    x_m2 = hp.hcrmax[0] - 0.5 * hp.hclsla
    y_m = 0.5 * x_m * tphb2
    y_m2 = 0.5 * x_m2 * tphb2
    irot_r = g3.gsrotm(g3.iagrot + 1, 90.0, -90.0, 90.0, 0.0, 0.0, 0.0)
    irot_l = g3.gsrotm(g3.iagrot + 1, 90.0, 90.0, 90.0, 0.0, 180.0, 0.0)
    g3.gspos("HBMO", 1, "HBAR", x_m, -y_m, 0.0, irot_r, "ONLY")
    g3.gspos("HBME", 1, "HBAR", x_m2, -y_m2, 0.0, irot_r, "ONLY")
    g3.gspos("HBMO", 2, "HBAR", x_m, y_m, 0.0, irot_l, "ONLY")
    g3.gspos("HBME", 2, "HBAR", x_m2, y_m2, 0.0, irot_l, "ONLY")

    # Cable notches HBN1 (BOX) & HBN2 (PARA -> TRAP)
    g3.gsvolu("HBN1", "BOX", inotch, [], subsystem="HC")
    p1_n1 = 0.5 * hp.hcwino[0]
    p3_n1 = 0.5 * hp.hcltno[0]
    z_n1 = hp.hczmax[0] - p3_n1
    g3.gsposp("HBN1", 1, "HBMO", -xmid + p1_n1, 0.0, z_n1, 0, "ONLY", [p1_n1, ymid, p3_n1])
    g3.gsposp("HBN1", 2, "HBMO", -xmid + p1_n1, 0.0, -z_n1, 0, "ONLY", [p1_n1, ymid, p3_n1])
    g3.gsposp("HBN1", 1, "HBME", -xmid2 + p1_n1, 0.0, z_n1, 0, "ONLY", [p1_n1, ymid2, p3_n1])
    g3.gsposp("HBN1", 2, "HBME", -xmid2 + p1_n1, 0.0, -z_n1, 0, "ONLY", [p1_n1, ymid2, p3_n1])

    g3.gsvolu("HBN2", "PARA", imhns, [], subsystem="HC")
    p1_n2 = 0.5 * hp.hcwino[1]
    p3_n2 = 0.5 * hp.hcltno[1]
    z_n2 = hp.hczmax[0] - p3_n2
    g3.gsposp("HBN2", 1, "HBMO", xmid - p1_n2, 0.0, z_n2, 0, "ONLY", [p1_n2, ymid, p3_n2, 15.0, 0.0, 0.0])
    g3.gsposp("HBN2", 2, "HBMO", xmid - p1_n2, 0.0, -z_n2, 0, "ONLY", [p1_n2, ymid, p3_n2, 15.0, 0.0, 0.0])
    g3.gsposp("HBN2", 1, "HBME", xmid2 - p1_n2, 0.0, z_n2, 0, "ONLY", [p1_n2, ymid2, p3_n2, 15.0, 0.0, 0.0])
    g3.gsposp("HBN2", 2, "HBME", xmid2 - p1_n2, 0.0, -z_n2, 0, "ONLY", [p1_n2, ymid2, p3_n2, 15.0, 0.0, 0.0])

    # 23 sensitive barrel streamer-tube layers HBLA, HBL1, HBL2
    g3.gsvolu("HBLA", "BOX", imhsn, [], subsystem="HC")
    g3.gsvolu("HBL1", "BOX", imhsn, [], subsystem="HC")
    g3.gsvolu("HBL2", "BOX", imhsn, [], subsystem="HC")

    rm = 0.5 * (hp.hcrmin[0] + hp.hcrmax[0] - hp.hclsla)
    wm = rm * tphb2
    dy_l = 0.5 * hp.hstrea
    eps = 0.5 * hp.hstrea * tphb2
    for ib in range(1, LHCNL + 1):
        y_l = -rm + hp.hclara[ib - 1]
        w_l = hp.hclawi[ib - 1]
        x_a = 0.5 * (w_l - eps - wm)
        dx_a = 0.5 * (w_l - eps)
        dz_a = hp.hczmax[0] - hp.hcltno[0]
        g3.gsposp("HBLA", ib, "HBMO", x_a, y_l, 0.0, 0, "ONLY", [dx_a, dy_l, dz_a])

        dx_b = 0.5 * (w_l - eps - hp.hcwino[1] - hp.hcwino[0])
        dz_b = 0.5 * hp.hcltno[0]
        x_b = 0.5 * (w_l - eps - wm) - 0.5 * (hp.hcwino[1] - hp.hcwino[0])
        z_b = hp.hczmax[0] - 0.5 * hp.hcltno[1]
        g3.gsposp("HBL1", ib, "HBMO", x_b, y_l, z_b, 0, "ONLY", [dx_b, dy_l, dz_b])
        g3.gsposp("HBL2", ib, "HBMO", x_b, y_l, -z_b, 0, "ONLY", [dx_b, dy_l, dz_b])

    for sname in ("HBLA", "HBL1", "HBL2"):
        g3.mark_sensitive(sname, "calorimeter")

    # ------------------------------------------------------------------
    # HCAL ENDCAPS (2 endcaps x 6 sextant modules, 7 inner + 15 outer layers)
    # ------------------------------------------------------------------
    pcon_hcp = [
        0.0, 360.0, 4.0,
        hp.hczmin[1], hp.hcrmin[1], hp.hcrmax[1],
        hp.hczmax[1] - 0.001, hp.hcrmin[1], hp.hcrmax[1],
        hp.hczmax[1] + 0.001, hp.hcrmin[2], hp.hcrmax[2] / cosx,
        hp.hczmax[2], hp.hcrmin[2], hp.hcrmax[2] / cosx,
    ]
    g3.gsvolu("HCPA", "PCON", imhns, pcon_hcp, subsystem="HC")
    g3.gsvolu("HCPB", "PCON", imhns, pcon_hcp, subsystem="HC")
    g3.gspos("HCPA", 1, "HCEA", 0.0, 0.0, 0.0, 0, "ONLY")
    g3.gspos("HCPB", 1, "HCEB", 0.0, 0.0, 0.0, 0, "ONLY")

    g3.gsdvn("HCMA", "HCPA", LPHCES, 2, subsystem="HC")
    g3.gsdvn("HCMB", "HCPB", LPHCES, 2, subsystem="HC")

    d60 = 60.0
    pcon_hcmo = list(pcon_hcp)
    pcon_hcmo[1] = d60
    g3.gsvolu("HCMO", "PCON", imhen, pcon_hcmo, subsystem="HC")
    irot_hcmo = g3.gsrotm(g3.iagrot + 1, 90.0, -30.0, 90.0, 60.0, 0.0, 0.0)
    g3.gspos("HCMO", 1, "HCMA", 0.0, 0.0, 0.0, irot_hcmo, "ONLY")
    g3.gspos("HCMO", 1, "HCMB", 0.0, 0.0, 0.0, irot_hcmo, "ONLY")

    # Last iron plate of endcap HCME
    g3.gsvolu("HCME", "TUBS", imedi, [hp.hcrmin[2], hp.hcrmax[2] / cosx, 0.5 * hp.hclsla, 0.0, d60], subsystem="HC")
    g3.gspos("HCME", 1, "HCMO", 0.0, 0.0, hp.hczmax[2] - 0.5 * hp.hclsla, 0, "ONLY")

    # 22 sensitive endcap streamer-tube layers HCLA (7 inner + 15 outer)
    g3.gsvolu("HCLA", "PCON", imhsn, [], subsystem="HC")
    z_l = hp.hczmin[1] + hp.hcirth + 0.5 * hp.hctuth
    half_s = 0.5 * hp.hstrea
    for ib in range(1, hp.nhcinl + 1):
        par_l = [0.0, d60, 2.0, -half_s, hp.hcrmin[1], hp.hcrmax[1], half_s, hp.hcrmin[1], hp.hcrmax[1]]
        g3.gsposp("HCLA", ib, "HCMO", 0.0, 0.0, z_l, 0, "ONLY", par_l)
        z_l += hp.hcsmth
    rmax_out = hp.hcrmax[2] / cosx
    for ib in range(hp.nhcinl + 1, hp.nhcinl + hp.nhcoul + 1):
        par_l = [0.0, d60, 2.0, -half_s, hp.hcrmin[2], rmax_out, half_s, hp.hcrmin[2], rmax_out]
        g3.gsposp("HCLA", ib, "HCMO", 0.0, 0.0, z_l, 0, "ONLY", par_l)
        z_l += hp.hcsmth
    g3.mark_sensitive("HCLA", "calorimeter")

    # Passive electronics/cables EPBX above inner HCAL endcap (agecpm.F IFL=2)
    kpm = store.algtdb("PMG1", 53000)
    if kpm is not None and kpm.nrow >= 7 and rlim[6] > hp.hcrmax[1] and zlim[3] > zlim[2]:
        try:
            ipmebx = g3.find_material("EC ELEC. BOX AVERAGE")
        except KeyError:
            ipmebx = None
        if ipmebx is not None:
            dz_bx = 0.5 * (zlim[3] - zlim[2])
            if "EPBX" not in g3.volumes:
                med_bx = g3.gstmed(
                    g3.iagmed + 1, "ELEC BOX IN NONUNI B$", ipmebx, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
                )
                g3.gsvolu("EPBX", "TUBE", med_bx, [], subsystem="HC")
            z_bx = zlim[2] + dz_bx
            epbx_name = g3.gsposp("EPBX", 1, "HCEA", 0.0, 0.0, z_bx, 0, "ONLY", [hp.hcrmax[1], rlim[6], dz_bx])
            g3.gsposp("EPBX", 1, "HCEB", 0.0, 0.0, z_bx, 0, "ONLY", [hp.hcrmax[1], rlim[6], dz_bx])

            if "ETCB" in g3.volumes and "EICB" in g3.volumes:
                r1_bx = kpm.rtabl(6, 9)
                if rlim[6] > r1_bx:
                    detca = (30.0, 60.0, 90.0, 30.0, 90.0, 0.0)
                    p4, p5 = RADEG * kpm.rtabl(3, 12), RADEG * kpm.rtabl(3, 13)
                    for i in range(1, 7):
                        g3.gsposp("ETCB", i, epbx_name, 0.0, 0.0, 0.0, 0, "ONLY", [r1_bx, rlim[6], dz_bx, p4, p5])
                        p4 += detca[i - 1]
                        p5 += detca[i - 1]
                    deica = (150.0, 0.0)
                    p4, p5 = RADEG * kpm.rtabl(4, 12), RADEG * kpm.rtabl(4, 13)
                    for i in range(1, 3):
                        g3.gsposp("EICB", i, epbx_name, 0.0, 0.0, 0.0, 0, "ONLY", [r1_bx, rlim[6], dz_bx, p4, p5])
                        p4 += deica[i - 1]
                        p5 += deica[i - 1]
                    g3.gsvolu("EPCB", "TUBS", 3, [], subsystem="HC")
                    p4, p5 = RADEG * kpm.rtabl(7, 12), RADEG * kpm.rtabl(7, 13)
                    for i in range(1, 13):
                        g3.gsposp("EPCB", i, epbx_name, 0.0, 0.0, 0.0, 0, "ONLY", [r1_bx, rlim[6], dz_bx, p4, p5])
                        p4 += 30.0
                        p5 += 30.0

    return hp
