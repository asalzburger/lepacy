"""Faithful Python ports of ALEPH TPC, Solenoid Coil, and Quadrupole builders.

Ports of:
- ``gal309/geom/agtpch.F`` (TPC field cages, Ar/CH4 active drift halves ``TPHF``,
  central mylar membrane, inner cage support rings, resistor chain, laser
  prisms/mirrors, and endplates).
- ``gal309/geom/agcoil.F`` (superconducting solenoid cryostat, body, inner/outer
  reinforcement rings, and stainless steel endplates).
- ``gal309/geom/agquad.F`` (forward/backward low-beta quadrupoles and pumping stations).
"""

from __future__ import annotations

import math

from .bos_daf import BosBankStore
from .geant3_builder import Geant3Builder

RADEG = 180.0 / math.pi


def _approx_intlen_cm(a: float, dens: float) -> float:
    """Standard nuclear interaction length approximation (cm) matching GEANT3 GHSIGM scaling."""
    if dens <= 0.0 or a <= 0.0:
        return 0.0
    # Empirical A^(1/3) relation: lambda_I [g/cm^2] ~ 35 * A^(1/3)
    return 35.0 * (a ** (1.0 / 3.0)) / dens


def read_tpc_dimensions(store: BosBankStore, tp_setup: int) -> tuple[float, float, float, float, float, float]:
    """Read ``(RTPCMN, RTPCMX, ZTPCMX, DRTPMN, DRTPMX, DZTPMX)`` (cm) from ``TCGD``."""
    tcgd = store.algtdb("TCGD", max(1, tp_setup))
    if tcgd is None or tcgd.nrow < 1:
        # Nominal ALEPH TPC dimensions (cm)
        return 31.0, 177.0, 220.0, 2.0, 3.0, 20.0
    # tcgdjj.h: JTCGTO=21..23 (overall Rmin, Rmax, Zmax), JTCGTT=24..26 (wall thicknesses)
    drtpmn = tcgd.rtabl(1, 24)
    drtpmx = tcgd.rtabl(1, 25)
    dztpmx = tcgd.rtabl(1, 26)
    rtpcmn = tcgd.rtabl(1, 21) + drtpmn
    rtpcmx = tcgd.rtabl(1, 22) - drtpmx
    ztpcmx = tcgd.rtabl(1, 23) - dztpmx
    return rtpcmn, rtpcmx, ztpcmx, drtpmn, drtpmx, dztpmx


def build_tpc(
    store: BosBankStore,
    g3: Geant3Builder,
    tp_setup: int,
    rlim: dict[int, float],
    zlim: dict[int, float],
) -> None:
    """Exact port of ``gal309/geom/agtpch.F``."""
    rtpcmn, rtpcmx, ztpcmx, drtpmn, drtpmx, dztpmx = read_tpc_dimensions(store, tp_setup)
    iagfld = 3 if g3.field_kg != 0.0 else 0

    # TPC materials from agtpch.F DATA TAB2
    imtwi = g3.gsmate(g3.iagmat + 1, "TPC Inner cage matter", 18.175, 8.869, 0.957, 33.82, 111.28)
    imtrh = g3.gsmate(g3.iagmat + 1, "TPC Rohacell support", 6.7, 3.6, 0.07, 805.8, 1204.79)
    imtwo = g3.gsmate(g3.iagmat + 1, "TPC Outer cage matter", 22.96, 11.09, 0.62, 44.07, 190.15)
    imtga = g3.gsmate(g3.iagmat + 1, "TPC GAS mixture Ar/CH4", 38.774, 17.492, 1.504e-3, 13284.0, 90390.0)
    imtmy = 26   # MYLAR
    imtav = 9    # ALUMINIUM
    imtg10 = 27  # G10 PC BOARD

    imwal = g3.gstmed(g3.iagmed + 1, "TPC inner wall med", imtwi, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.1, 0.02, 0.1)
    imact = g3.gstmed(g3.iagmed + 1, "TPC GAS medium", imtga, 1, iagfld, g3.field_kg, 90.0, 0.2, 0.2, 0.02, 0.1)

    # Overall TPC envelope TPCR inside CDET
    g3.gsvolu("TPCR", "TUBE", 1, [rlim[3], rlim[5], zlim[1]], subsystem="TP")
    g3.gspos("TPCR", 1, "CDET", 0.0, 0.0, 0.0, 0, "ONLY")

    # Active TPC cylinder and two drift halves TPHF (split at z=0 HV membrane)
    g3.gsvolu("TPC", "TUBE", imact, [rtpcmn, rtpcmx, ztpcmx], subsystem="TP")
    g3.gsvolu("TPHF", "TUBE", imact, [rtpcmn, rtpcmx, 0.5 * ztpcmx], subsystem="TP")
    g3.gspos("TPHF", 2, "TPC", 0.0, 0.0, 0.5 * ztpcmx, 0, "ONLY")
    g3.gspos("TPHF", 1, "TPC", 0.0, 0.0, -0.5 * ztpcmx, 2, "ONLY")
    g3.mark_sensitive("TPHF", "tracker")
    g3.gspos("TPC", 1, "TPCR", 0.0, 0.0, 0.0, 0, "ONLY")

    # Inner and outer field cages
    g3.gsvolu("TPWI", "TUBE", imwal, [rtpcmn - drtpmn, rtpcmn, ztpcmx], subsystem="TP")
    g3.gspos("TPWI", 1, "TPCR", 0.0, 0.0, 0.0, 0, "ONLY")

    med_ow = g3.gstmed(g3.iagmed + 1, "TPC OUTER WALL med", imtwo, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.1, 0.02, 0.1)
    g3.gsvolu("TPWO", "TUBE", med_ow, [rtpcmx, rtpcmx + drtpmx, ztpcmx], subsystem="TP")
    g3.gspos("TPWO", 1, "TPCR", 0.0, 0.0, 0.0, 0, "ONLY")

    # Passive details inside TPHF from PMG1 rows 81..93 (agtpch.F)
    kpm = store.algtdb("PMG1", 53000)
    if kpm is not None:
        med_sup = g3.gstmed(
            g3.iagmed + 1, "TPC INNERCAGE SUPPORT", imtav, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.1, 0.02, 0.1
        )
        if kpm.nrow > 80:
            dz_is = 0.5 * (ztpcmx - kpm.rtabl(81, 10))
            g3.gsvolu("TPIS", "TUBE", med_sup, [kpm.rtabl(81, 8), kpm.rtabl(81, 9), dz_is], subsystem="TP")
            g3.gspos("TPIS", 1, "TPHF", 0.0, 0.0, 0.5 * ztpcmx - dz_is, 0, "ONLY")

        if kpm.nrow > 81:
            # Central membrane inner support (Rohacell)
            med_mi = g3.gstmed(
                g3.iagmed + 1, "TPC Mylar inner sup", imtrh, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.1, 0.02, 0.1
            )
            dz_mi = 0.25 * (kpm.rtabl(82, 11) - kpm.rtabl(82, 10))
            g3.gsvolu("TPMI", "TUBE", med_mi, [kpm.rtabl(82, 8), kpm.rtabl(82, 9), dz_mi], subsystem="TP")
            g3.gspos("TPMI", 1, "TPHF", 0.0, 0.0, dz_mi - 0.5 * ztpcmx, 0, "ONLY")

            # Central membrane outer support (Al)
            med_mo = g3.gstmed(
                g3.iagmed + 1, "TPC Mylar outer sup", imtav, 0, iagfld, g3.field_kg, 10.0, 0.05, 0.1, 0.1, 0.1
            )
            dz_mo = 0.25 * (kpm.rtabl(83, 11) - kpm.rtabl(83, 10))
            g3.gsvolu("TPMO", "TUBE", med_mo, [kpm.rtabl(83, 8), kpm.rtabl(83, 9), dz_mo], subsystem="TP")
            g3.gspos("TPMO", 1, "TPHF", 0.0, 0.0, dz_mo - 0.5 * ztpcmx, 0, "ONLY")

            # Mylar membrane + inner/outer reinforcements (rows 84..86 via GSPOSP)
            med_mb = g3.gstmed(
                g3.iagmed + 1, "TPC MYLAR MEMBRANE ", imtmy, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.1, 0.02, 0.1
            )
            g3.gsvolu("TPMB", "TUBE", med_mb, [], subsystem="TP")
            for copy_no, row in ((1, 84), (2, 85), (3, 86)):
                dz_m = 0.25 * (kpm.rtabl(row, 11) - kpm.rtabl(row, 10))
                g3.gsposp(
                    "TPMB",
                    copy_no,
                    "TPHF",
                    0.0,
                    0.0,
                    dz_m - 0.5 * ztpcmx,
                    0,
                    "ONLY",
                    [kpm.rtabl(row, 8), kpm.rtabl(row, 9), dz_m],
                )

        if kpm.nrow > 86:
            # G10 reinforcing ring (row 87)
            med_g10 = g3.gstmed(
                g3.iagmed + 1, "TPC G10 reinf ring", imtg10, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.2, 0.02, 0.03
            )
            dz_g = 0.5 * (kpm.rtabl(87, 11) - kpm.rtabl(87, 10))
            z_g = 0.5 * (kpm.rtabl(87, 10) + kpm.rtabl(87, 11) - ztpcmx)
            g3.gsvolu("TPMG", "TUBE", med_g10, [kpm.rtabl(87, 8), kpm.rtabl(87, 9), dz_g], subsystem="TP")
            g3.gspos("TPMG", 1, "TPHF", 0.0, 0.0, z_g, 0, "ONLY")

            # Resistor chain (row 88)
            mat_rc = g3.gsmixt(
                g3.iagmat + 1,
                "TPC res chain matter",
                [63.54, 15.48, 12.70],
                [29.0, 7.84, 6.36],
                0.426,
                3,
                [0.900, 0.080, 0.020],
            )
            med_rc = g3.gstmed(
                g3.iagmed + 1, "TPC resistor chain", mat_rc, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.2, 0.02, 0.08
            )
            dz_rc = 0.5 * (kpm.rtabl(88, 11) - kpm.rtabl(88, 10))
            z_rc = 0.5 * (kpm.rtabl(88, 10) + kpm.rtabl(88, 11) - ztpcmx)
            g3.gsvolu(
                "TPRC",
                "TUBS",
                med_rc,
                [kpm.rtabl(88, 8), kpm.rtabl(88, 9), dz_rc, kpm.rtabl(88, 12) * RADEG, kpm.rtabl(88, 13) * RADEG],
                subsystem="TP",
            )
            g3.gspos("TPRC", 1, "TPHF", 0.0, 0.0, z_rc, 0, "ONLY")

            # Laser prism assemblies (row 89, 3 azimuthal positions)
            mat_pr = g3.gsmixt(
                g3.iagmat + 1,
                "TPC prism matter",
                [63.54, 12.70, 21.65],
                [29.0, 6.36, 10.80],
                0.685,
                3,
                [0.080, 0.029, 0.891],
            )
            med_pr = g3.gstmed(
                g3.iagmed + 1, "TPC prisms", mat_pr, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.2, 0.02, 0.05
            )
            dz_pr = 0.5 * (kpm.rtabl(89, 11) - kpm.rtabl(89, 10))
            z_pr = 0.5 * (kpm.rtabl(89, 10) + kpm.rtabl(89, 11) - ztpcmx)
            for idx in range(1, 4):
                phi1 = kpm.rtabl(89, 12) * RADEG + 120.0 * (idx - 1)
                phi2 = kpm.rtabl(89, 13) * RADEG + 120.0 * (idx - 1)
                cname = f"TPR{idx}"
                g3.gsvolu(cname, "TUBS", med_pr, [kpm.rtabl(89, 8), kpm.rtabl(89, 9), dz_pr, phi1, phi2], subsystem="TP")
                g3.gspos(cname, 1, "TPHF", 0.0, 0.0, z_pr, 0, "ONLY")

            # Laser mirror assemblies (rows 90..93, 4x3)
            mat_mi = g3.gsmixt(
                g3.iagmat + 1,
                "TPC mirror matter",
                [63.54, 12.70, 21.65],
                [29.0, 6.36, 10.80],
                0.285,
                3,
                [0.080, 0.029, 0.891],
            )
            med_mi = g3.gstmed(
                g3.iagmed + 1, "TPC mirrors", mat_mi, 0, iagfld, g3.field_kg, 0.1, 0.05, 0.2, 0.02, 0.08
            )
            for im in range(1, 5):
                row = 89 + im
                if row > kpm.nrow:
                    break
                dz_m = 0.5 * (kpm.rtabl(row, 11) - kpm.rtabl(row, 10))
                z_m = 0.5 * (kpm.rtabl(row, 10) + kpm.rtabl(row, 11) - ztpcmx)
                for idx in range(1, 4):
                    phi1 = kpm.rtabl(row, 12) * RADEG + 120.0 * (idx - 1)
                    phi2 = kpm.rtabl(row, 13) * RADEG + 120.0 * (idx - 1)
                    cname = f"TM{im}{idx}"
                    g3.gsvolu(
                        cname,
                        "TUBS",
                        med_mi,
                        [kpm.rtabl(row, 8), kpm.rtabl(row, 9), dz_m, phi1, phi2],
                        subsystem="TP",
                    )
                    g3.gspos(cname, 1, "TPHF", 0.0, 0.0, z_m, 0, "ONLY")

    # Endplates TPEP (Al/Air average)
    imtep = g3.gsmixt_materials(g3.iagmat + 1, "TPC ENDPLATE MATTER$", [9, 15], [0.9973, 0.0027], 0.405)
    med_ep = g3.gstmed(g3.iagmed + 1, "TP ENDPLATE VOLUME$", imtep, 0, iagfld, g3.field_kg, 20.0, 0.10, 0.1, 0.2, 0.1)
    g3.gsvolu("TPEP", "TUBE", med_ep, [rtpcmn - drtpmn, rtpcmx + drtpmx, 0.5 * dztpmx], subsystem="TP")
    z_ep = ztpcmx + 0.5 * dztpmx
    g3.gspos("TPEP", 1, "TPCR", 0.0, 0.0, z_ep, 0, "ONLY")
    g3.gspos("TPEP", 2, "TPCR", 0.0, 0.0, -z_ep, 2, "ONLY")


def build_coil(
    store: BosBankStore,
    g3: Geant3Builder,
    rlim: dict[int, float],
    zlim: dict[int, float],
) -> None:
    """Exact port of ``gal309/geom/agcoil.F``."""
    kco = store.algtdb("COG1", 1)
    if kco is None or kco.nrow < 11:
        return

    iagfld = 3 if g3.field_kg != 0.0 else 0
    iagfli = 1 if g3.field_kg != 0.0 else 0

    def rin(k: int) -> float:
        return kco.rtabl(k, 8)

    def dr(k: int) -> float:
        return kco.rtabl(k, 9)

    def rou(k: int) -> float:
        return rin(k) + dr(k)

    def zmn(k: int) -> float:
        return kco.rtabl(k, 10)

    def zwi(k: int) -> float:
        return kco.rtabl(k, 11)

    def zmx(k: int) -> float:
        return zmn(k) + zwi(k)

    rmax = rlim[7]
    zmax = zlim[3]

    # Overall COIL envelope inside ALEF (ageome.F)
    med_coil = g3.gstmed(g3.iagmed + 1, "COIL REGION$", 15, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("COIL", "TUBE", med_coil, [rlim[6], rlim[7], zlim[3]], subsystem="CO")
    g3.gspos("COIL", 1, "ALEF", 0.0, 0.0, 0.0, 0, "ONLY")

    imcby = g3.gsmate(
        g3.iagmat + 1, "COIL BODY AVERAGE  $", 26.98, 12.99, 1.13, 21.2, _approx_intlen_cm(26.98, 1.13)
    )
    imcbe = g3.gsmate(
        g3.iagmat + 1, "COIL END BODY AVE  $", 26.98, 12.99, 0.5, 48.0, _approx_intlen_cm(26.98, 0.5)
    )

    # Central COBY and end COEN sub-envelopes
    g3.gsvolu("COBY", "TUBE", 2, [rin(1), rmax, zmx(2)], subsystem="CO")
    dz_en = 0.5 * (zmax - zmx(2))
    g3.gsvolu("COEN", "TUBE", 3, [rin(1), rmax, dz_en], subsystem="CO")
    g3.gspos("COBY", 1, "COIL", 0.0, 0.0, 0.0, 0, "ONLY")
    z_en = zmax - dz_en
    g3.gspos("COEN", 1, "COIL", 0.0, 0.0, z_en, 0, "ONLY")
    g3.gspos("COEN", 2, "COIL", 0.0, 0.0, -z_en, 2, "ONLY")

    # Coil body inside & outside solenoid field
    med_bi = g3.gstmed(g3.iagmed + 1, "COIL BODY IN UNI BZ$", imcby, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("COBI", "TUBE", med_bi, [rin(1) + dr(4), rin(2), zmx(2)], subsystem="CO")
    g3.gspos("COBI", 1, "COBY", 0.0, 0.0, 0.0, 0, "ONLY")

    med_bo = g3.gstmed(g3.iagmed + 1, "COIL BODY OUT FIELD$", imcby, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("COBO", "TUBE", med_bo, [rin(2), rou(1) - dr(4), zmx(2)], subsystem="CO")
    g3.gspos("COBO", 1, "COBY", 0.0, 0.0, 0.0, 0, "ONLY")

    # Inner & outer reinforcement air envelopes
    imedr = g3.gstmed(g3.iagmed + 1, "COIL REINFOR UNI BZ $", 15, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("COIN", "TUBE", imedr, [rin(1), rin(1) + dr(4), zmx(2)], subsystem="CO")
    g3.gspos("COIN", 1, "COBY", 0.0, 0.0, 0.0, 0, "ONLY")

    imedo = g3.gstmed(g3.iagmed + 1, "COIL REINFOR NO FIELD$", 15, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("COUT", "TUBE", imedo, [rou(1) - dr(4), rou(1), zmx(2)], subsystem="CO")
    g3.gspos("COUT", 1, "COBY", 0.0, 0.0, 0.0, 0, "ONLY")

    # Aluminium reinforcement rings
    imeai = g3.gstmed(g3.iagmed + 1, "COIL RINGS IN UNI BZ$", 9, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)
    imeao = g3.gstmed(g3.iagmed + 1, "COIL RINGS NO FIELD$", 9, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)
    imean = g3.gstmed(g3.iagmed + 1, "COIL RINGS NON UNI BZ$", 9, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05)

    # Central ring
    g3.gsvolu("COCO", "TUBE", imeao, [rou(1) - dr(4), rou(1), zwi(4)], subsystem="CO")
    g3.gspos("COCO", 1, "COUT", 0.0, 0.0, 0.0, 0, "ONLY")
    g3.gsvolu("COCI", "TUBE", imeai, [rin(1), rin(1) + dr(4), zwi(4)], subsystem="CO")
    g3.gspos("COCI", 1, "COIN", 0.0, 0.0, 0.0, 0, "ONLY")

    # Edge rings
    z_edge = 0.5 * (2.0 * zmx(4) - zwi(4) - zmax - zmx(2))
    g3.gsvolu("COEO", "TUBE", imean, [rou(1) - dr(4), rou(1), 0.5 * zwi(4)], subsystem="CO")
    g3.gspos("COEO", 1, "COEN", 0.0, 0.0, z_edge, 0, "ONLY")
    g3.gsvolu("COEI", "TUBE", imean, [rin(1), rin(1) + dr(4), 0.5 * zwi(4)], subsystem="CO")
    g3.gspos("COEI", 1, "COEN", 0.0, 0.0, z_edge, 0, "ONLY")

    # Middle rings (6 pairs) with hollow air cutouts
    g3.gsvolu("COMI", "TUBE", imeai, [rin(1), rin(1) + dr(4), zwi(4)], subsystem="CO")
    g3.gsvolu("COMO", "TUBE", imeao, [rou(1) - dr(4), rou(1), zwi(4)], subsystem="CO")
    m = 1
    for n in range(1, 7):
        z_r = zmn(n + 4) + zwi(4)
        g3.gspos("COMI", m, "COIN", 0.0, 0.0, z_r, 0, "ONLY")
        g3.gspos("COMI", m + 1, "COIN", 0.0, 0.0, -z_r, 0, "ONLY")
        g3.gspos("COMO", m, "COUT", 0.0, 0.0, z_r, 0, "ONLY")
        g3.gspos("COMO", m + 1, "COUT", 0.0, 0.0, -z_r, 0, "ONLY")
        m += 2

    g3.gsvolu("COII", "TUBE", imedr, [rin(1) + dr(11), rin(1) + dr(4), 0.5 * zwi(11)], subsystem="CO")
    g3.gsvolu("COIO", "TUBE", imedo, [rou(1) - dr(4), rou(1) - dr(11), 0.5 * zwi(11)], subsystem="CO")
    g3.gspos("COII", 1, "COMI", 0.0, 0.0, 0.0, 0, "ONLY")
    g3.gspos("COIO", 1, "COMO", 0.0, 0.0, 0.0, 0, "ONLY")

    # Stainless steel endplates (9 cm INOX)
    med_ep = g3.gstmed(g3.iagmed + 1, "COIL ENDPL NON UNI B$", 20, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("COEP", "TUBE", med_ep, [rin(3), rou(3), 0.5 * zwi(3)], subsystem="CO")
    zor = 0.5 * (zmax + zmx(2))
    g3.gspos("COEP", 1, "COEN", 0.0, 0.0, zmn(3) + 0.5 * zwi(3) - zor, 0, "ONLY")

    # End coil body
    med_be = g3.gstmed(g3.iagmed + 1, "COIL BODY NON UNI B$", imcbe, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    dz_be = 0.5 * (zwi(1) - zwi(2) - zwi(3))
    g3.gsvolu("COBE", "TUBE", med_be, [rin(1) + dr(4), rou(1) - dr(4), dz_be], subsystem="CO")
    g3.gspos("COBE", 1, "COEN", 0.0, 0.0, zwi(2) + dz_be - zor, 0, "ONLY")


def build_quad(
    store: BosBankStore,
    g3: Geant3Builder,
    rlim: dict[int, float],
    zlim: dict[int, float],
    alzmax: float,
) -> None:
    """Exact port of ``gal309/geom/agquad.F``."""
    kqu = store.algtdb("QUG1", 1)
    if kqu is None or kqu.nrow < 4:
        return

    iagfld = 3 if g3.field_kg != 0.0 else 0

    # QUEA / QUEB envelopes inside ALEF (ageome.F)
    pcon_q = [0.0, 360.0, 2.0, zlim[2], 0.0, rlim[4], alzmax, 0.0, rlim[4]]
    g3.gsvolu("QUEA", "PCON", 2, pcon_q, subsystem="QU")
    g3.gspos("QUEA", 1, "ALEF", 0.0, 0.0, 0.0, 0, "ONLY")
    g3.gsvolu("QUEB", "PCON", 2, pcon_q, subsystem="QU")
    g3.gspos("QUEB", 1, "ALEF", 0.0, 0.0, 0.0, 2, "ONLY")

    impum = g3.gsmate(
        g3.iagmat + 1, "PUMPING STATION AVERA$", 55.85, 26.0, 0.84, 16.5, _approx_intlen_cm(55.85, 0.84)
    )
    imedp = g3.gstmed(g3.iagmed + 1, "PUMPS AND VALVES MED$", impum, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("QUPU", "TUBE", imedp, [], subsystem="QU")

    imedv = g3.gstmed(g3.iagmed + 1, "VACUUM IN PIPE MED$", 16, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("QUVA", "TUBE", imedv, [], subsystem="QU")

    imedq = g3.find_medium("BEAM VACUUM  MED", default=imedv)
    g3.gsvolu("QUVI", "TUBE", imedq, [], subsystem="QU")

    mat_q = g3.gsmate(
        g3.iagmat + 1, "QUADR TUBE MATTER$", 59.7, 27.5, 2.37, 5.62, _approx_intlen_cm(59.7, 2.37)
    )
    med_q = g3.gstmed(g3.iagmed + 1, "QUADR TUBE BODY $", mat_q, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)

    qur = ("QUEA", "QUEB")
    qu = ("QUAA", "QUAB")
    for idx in (1, 2):
        r_quad = 2 * idx - 1
        r_pump = 2 * idx
        dz_q = 0.5 * (alzmax - kqu.rtabl(r_quad, 10))
        g3.gsvolu(qu[idx - 1], "TUBE", med_q, [0.0, kqu.rtabl(r_quad, 9), dz_q], subsystem="QU")
        z_q = alzmax - dz_q
        y_q = kqu.rtabl(r_quad, 12)
        g3.gspos(qu[idx - 1], 1, qur[idx - 1], 0.0, y_q, z_q, 0, "ONLY")
        g3.gsposp("QUVI", 1, qu[idx - 1], 0.0, -y_q, 0.0, 0, "ONLY", [0.0, kqu.rtabl(r_quad, 8), dz_q])

        dz_p = 0.5 * (kqu.rtabl(r_quad, 10) - zlim[2])
        if dz_p > 0.0:
            z_p = zlim[2] + dz_p
            qupu_name = g3.gsposp("QUPU", 1, qur[idx - 1], 0.0, 0.0, z_p, 0, "ONLY", [0.0, kqu.rtabl(r_pump, 9), dz_p])
            if idx == 1:
                g3.gsposp("QUVA", 1, qupu_name, 0.0, 0.0, 0.0, 0, "ONLY", [0.0, kqu.rtabl(r_pump, 8), dz_p])
