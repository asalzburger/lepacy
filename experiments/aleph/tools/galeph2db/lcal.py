"""Faithful Python port of ALEPH Luminosity Calorimeter geometry (``gal309/geom/aglcal.F``).

Reads ``LCAL``, ``LMTY``, ``LSCO``, and ``LALI`` from ADBSCONS and constructs:
- ``LCEA``/``LCEB`` envelopes inside ``ECEA``/``ECEB``,
- Four half-cylindrical ``LCMO`` modules with alignment shifts from ``LALI``,
- Optional inner Pb ring ``LCSH`` (``period >= 199510``),
- Optional post-crack Pb/W absorber ``LSCP`` and sensitive NE110 scintillator ``LSCI`` (``period >= 199700``),
- Front-plate INOX screw region (``LSBR``, ``LSFR``, 9 × ``LSCR``),
- Inner gas box ``LCIN``, iron backplate ``LCBP``, aluminum side walls ``LCSI``/``LCSO``,
- Sensitive wire/pad stacks ``LC12`` (stacks 1+2) and ``LCS3`` (stack 3) with side walls/gaps/dowels/cutouts
  (``LCSW``, ``LCSG``, ``LCDL``, ``LEAD``), and rear aluminum plate ``LCCA``.
"""

from __future__ import annotations

import math

from .bos_daf import BosBankStore
from .geant3_builder import Geant3Builder

RADEG = 180.0 / math.pi


def read_lcal_bounds(store: BosBankStore, lc_setup: int) -> tuple[float, float, float] | None:
    """Return ``(rmin, rmax, zmax)`` (cm) for ``agchck.F`` envelope limits."""
    lcal = store.algtdb("LCAL", max(1, lc_setup))
    lsco = store.algtdb("LSCO", max(1, lc_setup))
    if lcal is None or lsco is None:
        return None
    nsubc = lcal.itabl(1, 5)  # JLCANS
    zl = lcal.rtabl(1, 9)     # JLCAZL
    zmax = max(abs(lsco.rtabl(i, 8)) + zl for i in range(1, min(nsubc, lsco.nrow) + 1))
    return lcal.rtabl(1, 7), lcal.rtabl(1, 8), zmax


def build_lcal(
    store: BosBankStore,
    g3: Geant3Builder,
    lc_setup: int,
    run_number: int,
    period: int,
    rlim: dict[int, float],
) -> bool:
    """Exact port of ``gal309/geom/aglcal.F``."""
    key_st = max(1, lc_setup)
    klcal = store.algtdb("LCAL", key_st)
    klmty = store.algtdb("LMTY", key_st)
    klsco = store.algtdb("LSCO", key_st)
    klali = store.algtdb("LALI", max(1, run_number))
    if any(b is None for b in (klcal, klmty, klsco, klali)):
        return False
    assert klcal is not None and klmty is not None and klsco is not None and klali is not None

    iagfld = 3 if g3.field_kg != 0.0 else 0
    imlfr, imlrg, imlbp = 9, 15, 10
    immyl, imcop, imgra, imlea, img10, iminx = 26, 11, 6, 13, 27, 20

    # Materials
    imaxc = g3.gsmixt(
        g3.iagmat + 1,
        "LCAL XE-CO2$",
        [12.011, 15.999, 131.3],
        [6.0, 8.0, 54.0],
        0.005107,
        3,
        [0.0211, 0.0562, 0.9227],
    )
    imane = g3.gsmixt(g3.iagmat + 1, "LCAL NE110 ", [12.011, 1.01], [6.0, 1.0], 1.032, -2, [9.0, 10.0])

    def mix_t(name: str, mids: list[int], thicks: list[float]) -> int:
        _, _, ww, dens = g3.agmix(mids, thicks)
        return g3.gsmixt_materials(g3.iagmat + 1, name, mids, ww, dens)

    imcay = mix_t(
        "LCAL MODU WIRE LAYER$",
        [immyl, imcop, img10, imgra, imlfr, imaxc],
        [0.036, 0.0050, 0.112, 0.002, 0.142, 0.288],
    )
    imati = mix_t("LCAL screws front plate", [imlfr, iminx], [6.058, 1.046])

    # LCEA / LCEB envelopes inside ECEA / ECEB
    imed_lc = g3.gstmed(g3.iagmed + 1, "LC CALO VOLUME$", imlrg, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    rc_ri = klcal.rtabl(1, 7)    # JLCARI
    rc_ro = klcal.rtabl(1, 8)    # JLCARO
    rc_zl = klcal.rtabl(1, 9)    # JLCAZL
    rc_ti = klcal.rtabl(1, 10)   # JLCATI
    rc_to = klcal.rtabl(1, 11)   # JLCATO
    rc_gi = klcal.rtabl(1, 12)   # JLCAGI
    rc_go = klcal.rtabl(1, 13)   # JLCAGO
    rc_gb = klcal.rtabl(1, 14)   # JLCAGB

    rmax = rc_ro
    for ix in range(1, min(4, klali.nrow) + 1):
        rmax = max(rmax, rc_ro + 0.5 * rc_gb + abs(klali.rtabl(ix, 4)))
        rmax = max(rmax, rc_ro + abs(klali.rtabl(ix, 5)))

    g3.gsvolu("LCEA", "TUBE", imed_lc, [rlim[9], rmax, 0.5 * rc_zl], subsystem="LC")
    g3.gsvolu("LCEB", "TUBE", imed_lc, [rlim[9], rmax, 0.5 * rc_zl], subsystem="LC")

    ecl = ("LCEA", "LCEB")
    ecn = ("ECEA", "ECEB")
    nsubc = min(2, klcal.itabl(1, 5), klsco.nrow)
    for i in range(1, nsubc + 1):
        x = klsco.rtabl(i, 6)
        y = klsco.rtabl(i, 7)
        z = abs(klsco.rtabl(i, 8)) + 0.5 * rc_zl
        g3.gspos(ecl[i - 1], 1, ecn[i - 1], x, y, z, 0, "ONLY")

    iagal = g3.gstmed(g3.iagmed + 1, "LC WALLS VOLUME $", imlfr, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    iagxc = g3.gstmed(g3.iagmed + 1, "LC PASSIVE GAS MIX$", imaxc, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)

    # Optional inner Pb ring (period >= 199510)
    iagpb = None
    if period >= 199510:
        iagpb = g3.gstmed(g3.iagmed + 1, "LC LEAD SHIELD ", imlea, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)
        g3.gsvolu("LCSH", "TUBS", iagpb, [rc_ri - 0.2, rc_ri, 0.5 * rc_zl, -90.0, 90.0], subsystem="LC")

    # Optional post-crack Pb/W absorber LSCP + sensitive NE110 scintillator LSCI (period >= 199700)
    has_scint = period >= 199700 and klcal.ncol >= 41 and klcal.rtabl(1, 30) > 0.0
    if has_scint:
        iagsi = iagpb if iagpb is not None else iagal
        if period >= 199800:
            imaw = g3.gsmate(g3.iagmat + 1, "LCAL TUNGSTEN", 180.0, 72.6, 18.3, 0.3755, 11.2)
            iagsi = g3.gstmed(g3.iagmed + 1, "LC W absorber ", imaw, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)
        g3.gsvolu(
            "LSCP", "BOX", iagsi, [0.5 * klcal.rtabl(1, 30), 0.5 * klcal.rtabl(1, 31), 0.5 * klcal.rtabl(1, 32)], subsystem="LC"
        )
        iagne = g3.gstmed(g3.iagmed + 1, "LC NE110 Scint.", imane, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)
        g3.gsvolu(
            "LSCI", "BOX", iagne, [0.5 * klcal.rtabl(1, 33), 0.5 * klcal.rtabl(1, 34), 0.5 * klcal.rtabl(1, 35)], subsystem="LC"
        )
        g3.mark_sensitive("LSCI", "calorimeter")

    # 4 half-cylindrical LCMO modules
    g3.gsvolu("LCMO", "TUBS", iagal, [rc_ri, rc_ro, 0.5 * rc_zl, -90.0, 90.0], subsystem="LC")
    placements_lcmo = [
        ("LCEA", 1, 0.5 * rc_gb + klali.rtabl(4, 4), klali.rtabl(4, 5), 0),
        ("LCEA", 2, -(0.5 * rc_gb - klali.rtabl(3, 4)), klali.rtabl(3, 5), 3),
        ("LCEB", 1, -(0.5 * rc_gb - klali.rtabl(1, 4)), klali.rtabl(1, 5), 3),
        ("LCEB", 2, 0.5 * rc_gb + klali.rtabl(2, 4), klali.rtabl(2, 5), 0),
    ]
    for mom, cn, xm, ym, ir in placements_lcmo:
        g3.gspos("LCMO", cn, mom, xm, ym, 0.0, ir, "ONLY")
        if period >= 199510:
            g3.gspos("LCSH", cn, mom, xm, ym, 0.0, ir, "ONLY")

    if has_scint:
        xp, yp = klcal.rtabl(1, 36), klcal.rtabl(1, 37)
        for idx, mom in ((1, "ECEA"), (2, "ECEB")):
            zp = abs(klsco.rtabl(idx, 8)) + rc_zl + 0.5 * klcal.rtabl(1, 32)
            g3.gspos("LSCP", 1, mom, xp, yp, zp, 0, "ONLY")
            g3.gspos("LSCP", 2, mom, xp, -yp, zp, 0, "ONLY")
        xn, yn = klcal.rtabl(1, 39), klcal.rtabl(1, 40)
        for idx, mom in ((1, "ECEA"), (2, "ECEB")):
            zn = abs(klsco.rtabl(idx, 8)) + rc_zl + klcal.rtabl(1, 32) + 0.5 * klcal.rtabl(1, 35)
            g3.gspos("LSCI", 1, mom, xn, yn, zn, 0, "ONLY")
            g3.gspos("LSCI", 2, mom, xn, -yn, zn, 0, "ONLY")

    # Front-plate INOX screw area (LSBR, LSFR, 9 x LSCR)
    if klcal.ncol >= 23:
        med_sc_area = g3.gstmed(
            g3.iagmed + 1, "LCAL INOX SCREWS AREA", imati, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
        )
        sd, sl = klcal.rtabl(1, 15), klcal.rtabl(1, 16)
        abi, abs_ = klcal.rtabl(1, 21), klcal.rtabl(1, 22)
        g3.gsvolu("LSBR", "BOX", med_sc_area, [0.5 * sd, 0.5 * (abs_ - abi), 0.5 * sl], subsystem="LC")
        z_br = -0.5 * rc_zl + 0.5 * sl
        g3.gspos("LSBR", 1, "LCMO", klcal.rtabl(1, 23), 0.5 * (abi + abs_), z_br, 0, "ONLY")
        g3.gspos("LSBR", 2, "LCMO", klcal.rtabl(1, 23), -0.5 * (abi + abs_), z_br, 0, "ONLY")

        sr = klcal.rtabl(1, 18)
        g3.gsvolu(
            "LSFR",
            "TUBS",
            iagal,
            [sr - 0.5 * sd, sr + 0.5 * sd, 0.5 * sl, klcal.rtabl(1, 19) * RADEG, klcal.rtabl(1, 20) * RADEG],
            subsystem="LC",
        )
        g3.gspos("LSFR", 1, "LCMO", 0.0, 0.0, z_br, 0, "ONLY")

        med_scr = g3.gstmed(
            g3.iagmed + 1, "LCAL INOX SCREWS MEDI", iminx, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
        )
        g3.gsvolu("LSCR", "TUBE", med_scr, [0.0, 0.5 * sd, 0.5 * sl], subsystem="LC")
        dphi_s = klcal.rtabl(1, 17)
        phi_s = -4.0 * dphi_s
        for isc in range(1, 10):
            g3.gspos("LSCR", isc, "LSFR", sr * math.cos(phi_s), sr * math.sin(phi_s), 0.0, 0, "ONLY")
            phi_s += dphi_s

    # Inner gas box LCIN and iron backplate LCBP
    fl = klmty.rtabl(1, 14)  # JLMTFL
    bl = klmty.rtabl(1, 16)  # JLMTBL
    zlcin = 0.5 * (rc_zl - fl - bl)
    g3.gsvolu("LCIN", "TUBS", iagxc, [rc_ri + rc_ti, rc_ro - rc_to, zlcin, -90.0, 90.0], subsystem="LC")
    g3.gspos("LCIN", 1, "LCMO", 0.0, 0.0, 0.5 * (fl - bl), 0, "ONLY")

    med_bp = g3.gstmed(g3.iagmed + 1, "LC BACK PLATE VOLUME$", imlbp, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 0.80)
    g3.gsvolu("LCBP", "TUBS", med_bp, [rc_ri, rc_ro, 0.5 * bl, -90.0, 90.0], subsystem="LC")
    g3.gspos("LCBP", 1, "LCMO", 0.0, 0.0, 0.5 * rc_zl - 0.5 * bl, 0, "ONLY")

    # Side aluminum spacers LCSI, LCSO
    g3.gsvolu("LCSI", "BOX", iagal, [0.5 * rc_ti, 0.5 * rc_gi, zlcin], subsystem="LC")
    y_si = rc_ri + rc_ti + 0.5 * rc_gi
    g3.gspos("LCSI", 1, "LCIN", 0.5 * rc_ti, y_si, 0.0, 0, "ONLY")
    g3.gspos("LCSI", 2, "LCIN", 0.5 * rc_ti, -y_si, 0.0, 0, "ONLY")

    g3.gsvolu("LCSO", "BOX", iagal, [0.5 * rc_ti, 0.5 * rc_go, zlcin], subsystem="LC")
    y_so = rc_ro - rc_to - 0.5 * rc_go
    g3.gspos("LCSO", 1, "LCIN", 0.5 * rc_ti, y_so, 0.0, 0, "ONLY")
    g3.gspos("LCSO", 2, "LCIN", 0.5 * rc_ti, -y_so, 0.0, 0, "ONLY")

    # Parameterized templates for stack cutouts
    g3.gsvolu("LCSW", "BOX", iagal, [], subsystem="LC")
    g3.gsvolu("LCSG", "BOX", iagxc, [], subsystem="LC")
    g3.gsvolu("LCDL", "TUBE", iagal, [], subsystem="LC")

    has_lead_cutout = klcal.ncol >= 29
    w50: list[float] = []
    w70: list[float] = []
    if has_lead_cutout:
        h1, b1, m1 = 0.5 * klcal.rtabl(1, 25), 0.5 * klcal.rtabl(1, 24), klcal.rtabl(1, 26) * RADEG
        h2, b2, m2 = 0.5 * klcal.rtabl(1, 28), 0.5 * klcal.rtabl(1, 27), klcal.rtabl(1, 29) * RADEG
        w50 = [0.0, 0.0, 0.0, h1, b1, 0.0001, m1, h1, b1, 0.0001, m1]
        w70 = [0.0, 0.0, 0.0, h2, b2, 0.0001, m2, h2, b2, 0.0001, m2]
        g3.gsvolu("LEAD", "TRAP", iagxc, [], subsystem="LC")

    # Sensitive Stack 1+2 (LC12) and Stack 3 (LCS3)
    mat_s12 = mix_t("LCAL LIGHT AVERAGE $", [imcay, imlea], [0.585, 0.280])
    med_s12 = g3.gstmed(g3.iagmed + 1, "LC STACK1+2 VOLUME$", mat_s12, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 0.80)
    r1sta = rc_ri + rc_ti + rc_gi
    r2sta = rc_ro - rc_to - rc_go
    ysta = r2sta - r1sta
    st1 = klmty.rtabl(1, 18)
    st2 = klmty.rtabl(1, 19)
    st3 = klmty.rtabl(1, 20)
    dz12 = 0.5 * (st1 + st2)
    g3.gsvolu("LC12", "TUBS", med_s12, [r1sta, r2sta, dz12, -90.0, 90.0], subsystem="LC")
    g3.gspos("LC12", 1, "LCIN", 0.0, 0.0, dz12 - zlcin, 0, "ONLY")
    g3.mark_sensitive("LC12", "calorimeter")

    mat_s3 = mix_t("LCAL DENSE AVERAGE $", [imcay, imlea], [0.585, 0.560])
    med_s3 = g3.gstmed(g3.iagmed + 1, "LC STACK3 VOLUME$", mat_s3, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 0.50)
    dz3 = 0.5 * st3
    g3.gsvolu("LCS3", "TUBS", med_s3, [r1sta, r2sta, dz3, -90.0, 90.0], subsystem="LC")
    g3.gspos("LCS3", 1, "LCIN", 0.0, 0.0, -zlcin + st1 + st2 + dz3, 0, "ONLY")
    g3.mark_sensitive("LCS3", "calorimeter")

    # Place side walls, gas gaps, dowels, and LEAD cutouts in both LC12 and LCS3
    iag1 = iag2 = iag3 = 0
    if has_lead_cutout:
        iag1 = g3.gsrotm(g3.iagrot + 1, 90.0, 0.0, 90.0, 270.0, 180.0, 0.0)
        iag2 = g3.gsrotm(g3.iagrot + 1, 90.0, 270.0, 90.0, 0.0, 0.0, 0.0)
        iag3 = g3.gsrotm(g3.iagrot + 1, 90.0, 90.0, 90.0, 0.0, 180.0, 0.0)

    rd_dl, xd_dl, yd_dl = klmty.rtabl(1, 28), klmty.rtabl(1, 29), klmty.rtabl(1, 30)
    y_sw = r1sta + 0.5 * ysta
    for mom, dz_st in (("LC12", dz12), ("LCS3", dz3)):
        g3.gsposp("LCSW", 1, mom, 0.5 * rc_ti, y_sw, 0.0, 0, "ONLY", [0.5 * rc_ti, 0.5 * ysta, dz_st])
        g3.gsposp("LCSW", 2, mom, 0.5 * rc_ti, -y_sw, 0.0, 0, "ONLY", [0.5 * rc_ti, 0.5 * ysta, dz_st])
        g3.gsposp("LCSG", 1, mom, rc_ti + 0.5 * rc_gi, y_sw, 0.0, 0, "ONLY", [0.5 * rc_gi, 0.5 * ysta, dz_st])
        g3.gsposp("LCSG", 2, mom, rc_ti + 0.5 * rc_gi, -y_sw, 0.0, 0, "ONLY", [0.5 * rc_gi, 0.5 * ysta, dz_st])
        g3.gsposp("LCDL", 1, mom, xd_dl, yd_dl, 0.0, 0, "ONLY", [0.0, rd_dl, dz_st])
        g3.gsposp("LCDL", 2, mom, xd_dl, -yd_dl, 0.0, 0, "ONLY", [0.0, rd_dl, dz_st])
        if has_lead_cutout:
            p50 = [dz_st] + w50[1:]
            p70 = [dz_st] + w70[1:]
            x1 = r1sta - 0.5 * p50[4]
            y1 = -p50[3]
            g3.gsposp("LEAD", 1, mom, x1, y1, 0.0, 0, "ONLY", p50)
            g3.gsposp("LEAD", 2, mom, x1, -y1, 0.0, iag1, "ONLY", p50)
            x2 = rc_gi + rc_ti + p70[3]
            y2 = r1sta
            g3.gsposp("LEAD", 3, mom, x2, y2, 0.0, iag2, "ONLY", p70)
            g3.gsposp("LEAD", 4, mom, x2, -y2, 0.0, iag3, "ONLY", p70)

    # Rear aluminum plate LCCA
    dz_ca = 0.5 * (klmty.rtabl(1, 26) + klmty.rtabl(1, 27))
    g3.gsvolu("LCCA", "TUBS", iagal, [r1sta, r2sta, dz_ca, -90.0, 90.0], subsystem="LC")
    g3.gspos("LCCA", 1, "LCIN", 0.0, 0.0, zlcin - dz_ca, 0, "ONLY")
    return True
