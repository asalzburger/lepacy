"""Faithful Python port of ALEPH ECAL geometry (``agecal.F``, ``agecpm.F``, ``agemat.F``)
and ECAL plane/corner solver (``evolpl.F``, ``evolcr.F``, ``vect4.F``).

Reads all ECAL volume planes and corners directly from ADBSCONS BOS banks
(``EVOL``, ``EVLF``, ``ELNF``, ``ECRP``, ``ESCO``, ``ECGN``, ``PMG1``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .bos_daf import BosBankStore
from .geant3_builder import Geant3Builder

RADEG = 180.0 / math.pi
PIBY6 = math.pi / 6.0


def _vect4(a: tuple[float, float, float, float], b: tuple[float, float, float, float], c: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Exact port of ``aleph316/edes/vect4.F``: 4D Euclidean cross-product intersecting 3 planes."""
    r1 = (a[1] * b[2] - a[2] * b[1]) * c[3] + (a[2] * c[1] - a[1] * c[2]) * b[3] + (b[1] * c[2] - b[2] * c[1]) * a[3]
    r2 = (a[2] * b[0] - a[0] * b[2]) * c[3] + (a[0] * c[2] - a[2] * c[0]) * b[3] + (b[2] * c[0] - b[0] * c[2]) * a[3]
    r3 = (a[0] * b[1] - a[1] * b[0]) * c[3] + (a[1] * c[0] - a[0] * c[1]) * b[3] + (b[0] * c[1] - b[1] * c[0]) * a[3]
    r4 = a[0] * (b[2] * c[1] - b[1] * c[2]) + a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[1] * c[0] - b[0] * c[1])
    return (r1, r2, r3, r4)


class EcalVolumeSolver:
    """Pure-Python port of ``EVOLPL`` + ``EVOLCR`` + ``ECTILT`` reading ADBSCONS banks."""

    def __init__(self, store: BosBankStore, ec_setup: int = 1) -> None:
        key = max(1, ec_setup)
        self.evol = store.algtdb("EVOL", key)
        self.evlf = store.algtdb("EVLF", key)
        self.elnf = store.algtdb("ELNF", key)
        self.ecrp = store.algtdb("ECRP", key)
        self.esco = store.algtdb("ESCO", key)
        self.ecgn = store.algtdb("ECGN", key)
        self.available = all(b is not None for b in (self.evol, self.evlf, self.elnf, self.ecrp, self.esco, self.ecgn))

        self.tilt_rad: float = 0.0
        self._evol_by_name: dict[str, int] = {}
        self._esco_eq: dict[int, int] = {}
        self._ecrp_by_et: dict[int, list[tuple[int, int, int, int]]] = {}
        self._evlf_by_evol: dict[int, list[tuple[int, int, int]]] = {}

        if self.available:
            assert (
                self.ecgn is not None
                and self.evol is not None
                and self.esco is not None
                and self.ecrp is not None
                and self.evlf is not None
            )
            self.tilt_rad = self.ecgn.rtabl(1, 43)  # JECGTI = 43
            for r in range(1, self.evol.nrow + 1):
                nm = self.evol.alstin(r, 2, 4).strip()
                self._evol_by_name[nm] = r
            for r in range(1, self.esco.nrow + 1):
                self._esco_eq[r] = self.esco.itabl(r, 22)  # JESCEQ = 22
            for r in range(1, self.ecrp.nrow + 1):
                ec = self.ecrp.itabl(r, 2)
                et = self.ecrp.itabl(r, 3)
                p1 = self.ecrp.itabl(r, 4)
                p2 = self.ecrp.itabl(r, 5)
                p3 = self.ecrp.itabl(r, 6)
                self._ecrp_by_et.setdefault(et, []).append((ec, p1, p2, p3))
            for r in range(1, self.evlf.nrow + 1):
                sg = self.evlf.itabl(r, 2)
                idefty = self.evlf.itabl(r, 3)
                idelnf = self.evlf.itabl(r, 4)
                idevol = self.evlf.itabl(r, 5)
                self._evlf_by_evol.setdefault(idevol, []).append((sg, idefty, idelnf))

    def corners(self, vol_name: str, sc: int) -> dict[int, tuple[float, float, float]]:
        """Return 1-based corner dict ``{corner_idx: (x, y, z)}`` (cm) for ``vol_name`` in subcomponent ``sc``."""
        if not self.available:
            raise RuntimeError("ECAL ADBSCONS banks (EVOL/EVLF/ELNF/ECRP/ESCO/ECGN) not available")
        assert self.evol is not None and self.elnf is not None

        key = vol_name.strip()
        if key not in self._evol_by_name:
            raise KeyError(f"EVOL volume '{vol_name}' not found")
        row = self._evol_by_name[key]
        if self.evol.itabl(row, 7) != self._esco_eq[sc]:
            raise ValueError(f"EVOL volume '{vol_name}' does not match subcomponent {sc}")

        idevol = self.evol.itabl(row, 1)
        et = self.evol.itabl(row, 8)

        planes: dict[int, tuple[float, float, float, float]] = {}
        for sg_i, idefty, idelnf in self._evlf_by_evol.get(idevol, ()):
            sg = float(sg_i)
            planes[idefty] = (
                sg * self.elnf.rtabl(idelnf, 6),
                sg * self.elnf.rtabl(idelnf, 7),
                sg * self.elnf.rtabl(idelnf, 8),
                sg * self.elnf.rtabl(idelnf, 9),
            )

        out: dict[int, tuple[float, float, float]] = {}
        for ec, p1, p2, p3 in self._ecrp_by_et.get(et, ()):
            r1, r2, r3, r4 = _vect4(planes[p1], planes[p2], planes[p3])
            if r4 != 0.0:
                inv = 1.0 / r4
                out[ec] = (r1 * inv, r2 * inv, r3 * inv)
            else:
                out[ec] = (0.0, 0.0, 0.0)
        return out


@dataclass
class EcalMaterialIds:
    imaxc: int
    imtin: int
    imfca: int
    imlay: int
    iemb12: int
    iembs3: int
    iembla: int
    iemeav: int
    iemarb: int
    imcay: int
    iemc12: int
    iemcs3: int
    iemrav: int
    iemlav: int
    iembav: int
    iemcav: int
    iemcs0: int
    ipmesp: int
    ipmhof: int
    ipmvef: int
    ipmtca: int
    ipmica: int
    ipmebx: int


def init_ecal_materials(g3: Geant3Builder) -> EcalMaterialIds:
    """Exact port of ``gal309/geom/agemat.F`` ECAL & passive-material mixtures."""
    imgra = 6
    iemalu = 9
    imcop = 11
    imlea = 13
    imsst = 20
    iempvc = 25
    immyl = 26
    img10 = 27

    imaxc = g3.find_material("XE-CO2 GAS 80-20%")
    imtin = g3.find_material("TIN  (Sn)")
    imfca = g3.find_material("ECAL FLAT CABLES")

    def mix_by_thickness(name: str, mids: list[int], thicks: list[float]) -> int:
        _, _, ww, dens = g3.agmix(mids, thicks)
        return g3.gsmixt_materials(g3.iagmat + 1, name, mids, ww, dens)

    # Barrel wire layer + stacks 1+2 and 3
    imlay = mix_by_thickness(
        "ECAL BARL WIRE LAYER$",
        [immyl, imcop, iempvc, imgra, iemalu, imaxc],
        [0.0375, 0.0035, 0.11, 0.0020, 0.142, 0.288],
    )
    iemb12 = mix_by_thickness("EC LIGHT AVERAGE BL$", [imlay, imlea], [0.583, 0.200])
    iembs3 = mix_by_thickness("EC DENSE AVERAGE BL$", [imlay, imlea], [0.583, 0.400])

    # Barrel passive side & end averages
    iembla = g3.gsmixt_materials(
        g3.iagmat + 1, "ECAL BL PASSIVE MAT $", [imfca, imsst, img10, imaxc], [0.2188, 0.4851, 0.2939, 0.0022], 1.33
    )
    iemeav = mix_by_thickness("END STACK AVERAGE$", [img10, imaxc], [0.5, 0.5])

    # Endcap resin pressure bag (C34 H41 N1 O7, rho=1.2)
    iemarb = g3.gsmixt(
        g3.iagmat + 1,
        "RESIN PRESSURE BAG$",
        [1.008, 12.011, 14.007, 15.999],
        [1.0, 6.0, 7.0, 8.0],
        1.2,
        -4,
        [41.0, 34.0, 1.0, 7.0],
    )

    # Endcap wire layer + stacks 1+2, 3, and 0
    imcay = mix_by_thickness(
        "ECAL ECAP WIRE LAYER$",
        [immyl, imcop, img10, imgra, iemalu, imaxc],
        [0.040, 0.0050, 0.155, 0.0020, 0.142, 0.288],
    )
    iemc12 = mix_by_thickness("EC LIGHT AVERAGE EC$", [imcay, imlea], [0.632, 0.200])
    iemcs3 = mix_by_thickness("EC DENSE AVERAGE EC$", [imcay, imlea], [0.632, 0.400])

    iemrav = mix_by_thickness(
        "ECAP RIGHT AVERAGE $",
        [img10, imaxc, imfca],
        [0.2 * 0.9875 + 0.765 * 0.8223, 0.2 * 0.0125 + 0.765 * 0.0102, 0.765 * 0.1675],
    )
    iemlav = mix_by_thickness(
        "ECAP LEFT AVERAGE  $",
        [img10, imaxc, imfca, iemalu, iemc12],
        [1.6 * 0.7693 + 0.765 * 0.8223, 1.6 * 0.0044 + 0.765 * 0.0102, 0.765 * 0.1675, 1.6 * 0.2263, 0.3],
    )
    iembav = mix_by_thickness(
        "ECAP BOTTOM AVERAGE $",
        [img10, imaxc, imlea, iemalu, iemc12],
        [1.6 * 0.1602 + 0.165, 1.6 * 0.0006, 1.6 * 0.7921, 1.6 * 0.0471, 0.4],
    )
    iemcav = mix_by_thickness("EC LEFT+RIGHT AVERAGE$", [iemrav, iemlav], [0.965, 2.665])
    iemcs0 = mix_by_thickness("EC VERY FIRST LAYER$", [imcay, iemalu], [0.632, 0.200])

    # Endcap petal support, TPC feet, TPC/ITC cables, ECAL electronics boxes
    ipmesp = g3.gsmixt_materials(
        g3.iagmat + 1,
        "ECAL PETAL SUPPORT  $",
        [iemalu, imsst, imcop, imtin, img10],
        [0.4313, 0.4655, 0.0706, 0.0053, 0.0273],
        2.853,
    )
    ipmhof = g3.gsmixt_materials(g3.iagmat + 1, "TPC HORIZONTAL FEET$", [iemalu], [1.0], 0.529)
    ipmvef = g3.gsmixt_materials(g3.iagmat + 1, "TPC VERTICAL  FEET $", [iemalu, imsst], [0.3028, 0.6972], 1.64)
    ipmtca = g3.gsmixt_materials(g3.iagmat + 1, "TPC CABLES AVERAGE$", [imcop, iempvc], [0.3092, 0.6908], 1.395)
    ipmica = g3.gsmixt_materials(g3.iagmat + 1, "ITC CABLES AVERAGE$", [imcop, iempvc], [0.4132, 0.5868], 1.49)
    ipmebx = g3.gsmixt_materials(
        g3.iagmat + 1, "EC ELEC. BOX AVERAGE$", [imcop, iemalu, imfca], [0.5161, 0.4193, 0.0646], 1.20
    )

    return EcalMaterialIds(
        imaxc=imaxc,
        imtin=imtin,
        imfca=imfca,
        imlay=imlay,
        iemb12=iemb12,
        iembs3=iembs3,
        iembla=iembla,
        iemeav=iemeav,
        iemarb=iemarb,
        imcay=imcay,
        iemc12=iemc12,
        iemcs3=iemcs3,
        iemrav=iemrav,
        iemlav=iemlav,
        iembav=iembav,
        iemcav=iemcav,
        iemcs0=iemcs0,
        ipmesp=ipmesp,
        ipmhof=ipmhof,
        ipmvef=ipmvef,
        ipmtca=ipmtca,
        ipmica=ipmica,
        ipmebx=ipmebx,
    )


def _trd1_from_corners(c: dict[int, tuple[float, float, float]]) -> tuple[float, float, float, float]:
    """Standard ECAL barrel/endcap TRD1 parameters ``(dx1, dx2, dy, dz)`` from 8 corners."""
    dx1 = c[3][0]
    dx2 = c[7][0]
    dy = c[1][2]
    dz = 0.5 * (c[1][1] - c[5][1])
    return dx1, dx2, dy, dz


def _place_endcap_split_stack(
    g3: Geant3Builder,
    vol_inner: str,
    vol_outer: str,
    c: dict[int, tuple[float, float, float]],
    ymi: float,
    zmi: float,
    *,
    copy_inner: int = 1,
    copy_outer: int = 1,
    z_override: tuple[float, float] | None = None,
) -> tuple[float, float]:
    """Place a 2-piece ECAL endcap petal stack (``ECS*`` + ``EDS*`` or ``ECSP``) inside ``ECIN``."""
    dx1 = 0.5 * (c[3][0] - c[1][0])
    dx2 = 0.5 * (c[7][0] - c[5][0])
    dy = 0.5 * (c[1][2] - c[2][2])
    ymid = 0.5 * (c[5][1] + c[7][1])
    dz1 = 0.5 * (c[1][1] - ymid)
    x = 0.5 * (c[1][0] + c[3][0])
    y = 0.5 * (c[1][2] + c[2][2]) - zmi
    z1 = -0.5 * (c[1][1] + ymid) - ymi
    z1_use = z_override[0] if z_override is not None else z1
    g3.gsposp(vol_inner, copy_inner, "ECIN", x, y, z1_use, 0, "ONLY", [dx1, dx2, dy, dz1])

    dx1_b = dx2
    dx2_b = 0.5 * (c[11][0] - c[9][0])
    dz2 = 0.5 * (ymid - c[9][1])
    z2 = -0.5 * (ymid + c[9][1]) - ymi
    z2_use = z_override[1] if z_override is not None else z2
    g3.gsposp(vol_outer, copy_outer, "ECIN", x, y, z2_use, 0, "ONLY", [dx1_b, dx2_b, dy, dz2])
    return z1, z2


def _build_ecal_passive_endcap(
    store: BosBankStore,
    g3: Geant3Builder,
    mats: EcalMaterialIds,
    rlim: dict[int, float],
    zlim: dict[int, float],
    egriec: float,
    alrmax: float,
    alzmax: float,
    ecbx_name: str,
) -> None:
    """Port of ``gal309/geom/agecpm.F`` (``IFL = 1``: passive cables, TPC feet, electronics boxes, petal support)."""
    kpm = store.algtdb("PMG1", 53000)
    if kpm is None or kpm.nrow < 80:
        return

    iagfld = 3 if g3.field_kg != 0.0 else 0
    iagfli = 1 if g3.field_kg != 0.0 else 0

    def rmin(row: int) -> float:
        return kpm.rtabl(row, 8)

    def rmax(row: int) -> float:
        return kpm.rtabl(row, 9)

    def zmin(row: int) -> float:
        return kpm.rtabl(row, 10)

    def zmax(row: int) -> float:
        return kpm.rtabl(row, 11)

    def phimi(row: int) -> float:
        return kpm.rtabl(row, 12)

    def phima(row: int) -> float:
        return kpm.rtabl(row, 13)

    rmi = min(rmin(i) for i in range(1, 5))
    rma = max(rmax(i) for i in range(1, 5))
    zmi = max(min(zmin(i) for i in range(1, 5)), zlim[1])
    zma = max(zmax(i) for i in range(1, 5))
    zpmat = zma - zmi
    if zpmat <= 0.0:
        return

    med_air = g3.gstmed(g3.iagmed + 1, "PASS. MAT. BETW.MODU$", 15, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("EPBA", "TUBE", med_air, [rmi, min(rma, rlim[6]), 0.5 * zpmat], subsystem="EC")
    g3.gsvolu("EPBB", "TUBE", med_air, [rmi, min(rma, rlim[6]), 0.5 * zpmat], subsystem="EC")
    g3.gsvolu("EPCA", "TUBS", med_air, [], subsystem="EC")
    z_pb = zlim[1] + 0.5 * zpmat
    g3.gspos("EPBA", 1, "ECEA", 0.0, 0.0, z_pb, 0, "ONLY")
    g3.gspos("EPBB", 1, "ECEB", 0.0, 0.0, z_pb, 0, "ONLY")

    dz_pa = 0.5 * (zlim[2] - zlim[1] - zpmat)
    if dz_pa > 0.0 and rlim[6] > egriec:
        med_eb = g3.gstmed(
            g3.iagmed + 1, "ELEC. BOX ABOVE ECAL$", mats.ipmebx, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
        )
        g3.gsvolu("EPAA", "TUBE", med_eb, [egriec, rlim[6], dz_pa], subsystem="EC")
        g3.gsvolu("EPAB", "TUBE", med_eb, [egriec, rlim[6], dz_pa], subsystem="EC")
        z_pa = zlim[1] + dz_pa + zpmat
        g3.gspos("EPAA", 1, "ECEA", 0.0, 0.0, z_pa, 0, "ONLY")
        g3.gspos("EPAB", 1, "ECEB", 0.0, 0.0, z_pa, 0, "ONLY")

        p4 = RADEG * phimi(7)
        p5 = RADEG * phima(7)
        zb = 0.5 * (zlim[2] + zmax(7)) - z_pa
        dz_b = 0.5 * (zlim[2] - zmax(7))
        for i in range(1, 13):
            g3.gsposp("EPCA", i, "EPAA", 0.0, 0.0, 0.0, 0, "ONLY", [egriec, rlim[6], dz_pa, p4, p5])
            if dz_b > 0.0:
                g3.gsposp("EPCA", i, "EPAB", 0.0, 0.0, zb, 0, "ONLY", [egriec, rlim[6], dz_b, p4, p5])
            p4 += 30.0
            p5 += 30.0

    # TPC horizontal & vertical support feet between barrel and endcaps
    med_hf = g3.gstmed(
        g3.iagmed + 1, "TPC HORIZONTAL FOOT $", mats.ipmhof, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    g3.gsvolu("ETHF", "TUBS", med_hf, [], subsystem="EC")
    med_vf = g3.gstmed(
        g3.iagmed + 1, "TPC VERTICAL FOOT   $", mats.ipmvef, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    g3.gsvolu("ETVF", "TUBS", med_vf, [], subsystem="EC")

    for copy_no, row_phi, row_dim, vname in (
        (1, 1, 1, "ETHF"),
        (2, 9, 1, "ETHF"),
        (1, 2, 2, "ETVF"),
        (2, 10, 2, "ETVF"),
    ):
        par = [
            rmin(row_dim),
            min(rlim[6], rmax(row_dim)),
            0.5 * (zmax(row_dim) - zmin(row_dim)),
            RADEG * phimi(row_phi),
            RADEG * phima(row_phi),
        ]
        if par[2] > 0.0 and par[1] > par[0]:
            g3.gsposp(vname, copy_no, "EPBA", 0.0, 0.0, 0.0, 0, "ONLY", par)
            g3.gsposp(vname, copy_no, "EPBB", 0.0, 0.0, 0.0, 0, "ONLY", par)

    # TPC & ITC cables between barrel and endcaps
    med_tca = g3.gstmed(
        g3.iagmed + 1, "TPC CABLES IN UNI. B$", mats.ipmtca, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    g3.gsvolu("ETCA", "TUBS", med_tca, [], subsystem="EC")
    med_ica = g3.gstmed(
        g3.iagmed + 1, "ITC CABLES IN UNI. B$", mats.ipmica, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    g3.gsvolu("EICA", "TUBS", med_ica, [], subsystem="EC")
    # Also register non-uniform-field cable media for future HCAL/IFL=2 reuse
    med_tcb = g3.gstmed(
        g3.iagmed + 1, "TPC CABLES NON UNI B$", mats.ipmtca, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    g3.gsvolu("ETCB", "TUBS", med_tcb, [], subsystem="EC")
    med_icb = g3.gstmed(
        g3.iagmed + 1, "ITC CABLES NON UNI B$", mats.ipmica, 0, iagfli, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    g3.gsvolu("EICB", "TUBS", med_icb, [], subsystem="EC")

    for i in range(1, 34):
        j = i + 10
        dz_c = 0.5 * (zmax(j) - zmin(j))
        rmx_c = min(rlim[6], rmax(j))
        if dz_c > 0.0 and rmx_c > rmin(j):
            g3.gsposp("ETCA", i, "EPBA", 0.0, 0.0, 0.0, 0, "ONLY", [rmin(j), rmx_c, dz_c, RADEG * phimi(j), RADEG * phima(j)])

    for i in range(1, 37):
        j = i + 43
        dz_c = 0.5 * (zmax(j) - zmin(j))
        rmx_c = min(rlim[6], rmax(j))
        if dz_c > 0.0 and rmx_c > rmin(j):
            g3.gsposp("ETCA", i, "EPBB", 0.0, 0.0, 0.0, 0, "ONLY", [rmin(j), rmx_c, dz_c, RADEG * phimi(j), RADEG * phima(j)])

    if dz_pa > 0.0 and rlim[6] > egriec:
        detca = (30.0, 60.0, 90.0, 30.0, 90.0, 0.0)
        p4, p5 = RADEG * phimi(3), RADEG * phima(3)
        for i in range(1, 7):
            g3.gsposp("ETCA", i, "EPAA", 0.0, 0.0, 0.0, 0, "ONLY", [egriec, rlim[6], dz_pa, p4, p5])
            g3.gsposp("ETCA", i, "EPAB", 0.0, 0.0, 0.0, 0, "ONLY", [egriec, rlim[6], dz_pa, p4, p5])
            p4 += detca[i - 1]
            p5 += detca[i - 1]

        deica = (150.0, 0.0)
        p4, p5 = RADEG * phimi(4), RADEG * phima(4)
        for i in range(1, 3):
            g3.gsposp("EICA", i, "EPAA", 0.0, 0.0, 0.0, 0, "ONLY", [egriec, rlim[6], dz_pa, p4, p5])
            g3.gsposp("EICA", i, "EPAB", 0.0, 0.0, 0.0, 0, "ONLY", [egriec, rlim[6], dz_pa, p4, p5])
            p4 += deica[i - 1]
            p5 += deica[i - 1]

    # Endcap petal support plate ECSU inside ECBX
    med_su = g3.gstmed(
        g3.iagmed + 1, "END CAP SUPPORT PLATE", mats.ipmesp, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    x1 = rmin(80) * abs(math.tan(phimi(80)))
    x2 = rmax(80) * abs(math.tan(phima(80)))
    dy_su = 0.5 * (zmax(80) - zmin(80))
    dz_su = 0.5 * (rmax(80) - rmin(80))
    if dy_su > 0.0 and dz_su > 0.0:
        g3.gsvolu("ECSU", "TRD1", med_su, [x1, x2, dy_su, dz_su], subsystem="EC")
        g3.gspos("ECSU", 1, ecbx_name, 0.0, 0.0, 0.0, 0, "ONLY")


def build_ecal(
    store: BosBankStore,
    g3: Geant3Builder,
    ec_setup: int,
    rlim: dict[int, float],
    zlim: dict[int, float],
    *,
    alrmax: float = 650.0,
    alzmax: float = 600.0,
) -> EcalMaterialIds | None:
    """Exact port of ``gal309/geom/agecal.F`` + ``agecpm.F(1)``."""
    solver = EcalVolumeSolver(store, ec_setup)
    if not solver.available:
        return None

    mats = init_ecal_materials(g3)
    iagfld = 3 if g3.field_kg != 0.0 else 0
    tilt = solver.tilt_rad
    cos15 = math.cos(0.5 * PIBY6)
    rmx = rlim[6]

    # Overall ECBL barrel envelope inside ALEF (ageome.F)
    med_ecbl = g3.gstmed(g3.iagmed + 1, "EC BARREL REGION$", 15, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("ECBL", "TUBE", med_ecbl, [rlim[5], rlim[6], zlim[1]], subsystem="EC")
    g3.gspos("ECBL", 1, "ALEF", 0.0, 0.0, 0.0, 0, "ONLY")

    # ------------------------------------------------------------------
    # ECAL BARREL (12 azimuthal modules)
    # ------------------------------------------------------------------
    c_bext = solver.corners("B external", 2)
    imedr = g3.gstmed(g3.iagmed + 1, "EC BARREL VOLUME$", 15, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    g3.gsvolu("EBAL", "TUBE", imedr, [abs(c_bext[1][1]), rmx, c_bext[1][2]], subsystem="EC")
    g3.gspos("EBAL", 1, "ECBL", 0.0, 0.0, 0.0, 0, "ONLY")

    c0 = tilt * RADEG if tilt < 0.0 else (tilt * RADEG - 30.0)
    g3.gsdvn2("EBAR", "EBAL", 12, 2, c0, imedr, subsystem="EC")

    imfrm = g3.gstmed(g3.iagmed + 1, "EC ALU FRAMES   $", 9, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    dx1, dx2, dy, dz = _trd1_from_corners(c_bext)
    zmid1 = -0.5 * (c_bext[1][1] + c_bext[5][1])
    g3.gsvolu("EBMO", "TRD1", imfrm, [dx1, dx2, dy, dz], subsystem="EC")

    c_rail = solver.corners("B rail", 2)
    dx1_r, dx2_r, dy_r, dz_r = _trd1_from_corners(c_rail)
    zmid9 = -0.5 * (c_rail[1][1] + c_rail[5][1])
    g3.gsvolu("EBRA", "TRD1", imfrm, [dx1_r, dx2_r, dy_r, dz_r], subsystem="EC")

    irot_mod = g3.gsrotm(g3.iagrot + 1, 90.0, 90.0, 0.0, 0.0, 90.0, 0.0)
    g3.gspos("EBRA", 1, "EBAR", zmid9, 0.0, 0.0, irot_mod, "ONLY")
    g3.gspos("EBMO", 1, "EBAR", zmid1, 0.0, 0.0, irot_mod, "ONLY")

    # EBIN internal box inside EBMO
    c_bin = solver.corners("B internal", 2)
    med_bla = g3.gstmed(
        g3.iagmed + 1, "ECBL AV. PASSIVE MED$", mats.iembla, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    dx1_i, dx2_i, yebin, zebin = _trd1_from_corners(c_bin)
    zmid2 = -0.5 * (c_bin[1][1] + c_bin[5][1])
    g3.gsvolu("EBIN", "TRD1", med_bla, [dx1_i, dx2_i, yebin, zebin], subsystem="EC")
    g3.gspos("EBIN", 1, "EBMO", 0.0, 0.0, zmid2 - zmid1, 0, "ONLY")

    # Barrel end parts EBND + aluminum endplate EBEP
    med_eav = g3.gstmed(
        g3.iagmed + 1, "EC BL ENDPART MEDIUM$", mats.iemeav, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    c_pend = solver.corners("B positive end", 2)
    dy_end = 0.5 * (c_pend[1][2] - c_pend[2][2])
    dz_end = 0.5 * (c_pend[1][1] - c_pend[5][1])
    g3.gsvolu("EBND", "TRD1", med_eav, [c_pend[3][0], c_pend[7][0], dy_end, dz_end], subsystem="EC")
    y_end = yebin - dy_end
    g3.gspos("EBND", 1, "EBIN", 0.0, y_end, 0.0, 0, "ONLY")
    g3.gspos("EBND", 2, "EBIN", 0.0, -y_end, 0.0, 3, "ONLY")

    c_ep = solver.corners("B endplate 1", 2)
    g3.gsvolu("EBEP", "BOX", imfrm, [abs(c_ep[1][0]), 0.5 * (c_ep[1][2] - c_ep[2][2]), zebin], subsystem="EC")
    g3.gspos("EBEP", 1, "EBND", 0.0, -y_end + 0.5 * (c_ep[1][2] + c_ep[2][2]), 0.0, 0, "ONLY")

    # PVC stack separators EBSP + Barrel stacks EBS1, EBS2, EBS3
    med_pvc = g3.gstmed(
        g3.iagmed + 1, "PVC STACK SEPARATOR $", 25, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    g3.gsvolu("EBSP", "TRD1", med_pvc, [], subsystem="EC")

    med_b12 = g3.gstmed(
        g3.iagmed + 1, "EC STACK 1+2 BARREL$", mats.iemb12, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    c_s1 = solver.corners("B stack1", 2)
    p_s1 = list(_trd1_from_corners(c_s1))
    g3.gsvolu("EBS1", "TRD1", med_b12, p_s1, subsystem="EC")
    z_cur = -zebin + p_s1[3]
    g3.gspos("EBS1", 1, "EBIN", 0.0, 0.0, z_cur, 0, "ONLY")
    z_cur += p_s1[3]

    c_pvc1 = solver.corners("B PVC layer 1", 2)
    p_pvc1 = list(_trd1_from_corners(c_pvc1))
    z_cur += p_pvc1[3]
    g3.gsposp("EBSP", 1, "EBIN", 0.0, 0.0, z_cur, 0, "ONLY", p_pvc1)
    z_cur += p_pvc1[3]

    c_s2 = solver.corners("B stack2", 2)
    p_s2 = list(_trd1_from_corners(c_s2))
    g3.gsvolu("EBS2", "TRD1", med_b12, p_s2, subsystem="EC")
    z_cur += p_s2[3]
    g3.gspos("EBS2", 1, "EBIN", 0.0, 0.0, z_cur, 0, "ONLY")
    z_cur += p_s2[3]

    c_pvc2 = solver.corners("B PVC layer 2", 2)
    p_pvc2 = list(_trd1_from_corners(c_pvc2))
    z_cur += p_pvc2[3]
    g3.gsposp("EBSP", 2, "EBIN", 0.0, 0.0, z_cur, 0, "ONLY", p_pvc2)

    med_b3 = g3.gstmed(
        g3.iagmed + 1, "EC STACK 3 BARREL$", mats.iembs3, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 0.5
    )
    c_s3 = solver.corners("B stack3", 2)
    p_s3 = list(_trd1_from_corners(c_s3))
    g3.gsvolu("EBS3", "TRD1", med_b3, p_s3, subsystem="EC")
    g3.gspos("EBS3", 1, "EBIN", 0.0, 0.0, zebin - p_s3[3], 0, "ONLY")

    for sname in ("EBS1", "EBS2", "EBS3"):
        g3.mark_sensitive(sname, "calorimeter")

    # ------------------------------------------------------------------
    # ECAL ENDCAPS (2 endcaps x 12 petal modules)
    # ------------------------------------------------------------------
    c_eext = solver.corners("E grand external", 1)
    egriec = abs(c_eext[5][1]) / cos15
    pcon_ecp = [
        0.0, 360.0, 2.0,
        c_eext[2][2], abs(c_eext[1][1]), egriec,
        c_eext[1][2], abs(c_eext[1][1]), egriec,
    ]
    g3.gsvolu("ECPA", "PCON", imedr, pcon_ecp, subsystem="EC")
    g3.gsvolu("ECPB", "PCON", imedr, pcon_ecp, subsystem="EC")

    for idx, (ecp, ecn) in enumerate((("ECPA", "ECEA"), ("ECPB", "ECEB")), start=1):
        doff = (tilt * RADEG - 15.0) if idx == 1 else (-tilt * RADEG - 15.0)
        irot_ec = g3.gsrotm(g3.iagrot + 1, 90.0, doff, 90.0, 90.0 + doff, 0.0, 0.0)
        g3.gspos(ecp, 1, ecn, 0.0, 0.0, 0.0, irot_ec, "ONLY")

    g3.gsdvn("ECMA", "ECPA", 12, 2, subsystem="EC")
    g3.gsdvn("ECMB", "ECPB", 12, 2, subsystem="EC")

    g3.gsvolu(
        "ECMO",
        "TRD1",
        imfrm,
        [c_eext[3][0], c_eext[7][0], 0.5 * (c_eext[1][2] - c_eext[2][2]), 0.5 * (c_eext[1][1] - c_eext[5][1])],
        subsystem="EC",
    )
    ymi = -0.5 * (c_eext[1][1] + c_eext[5][1])
    zmi = 0.5 * (c_eext[1][2] + c_eext[2][2])
    irot_ep = g3.gsrotm(g3.iagrot + 1, 90.0, 90.0, 0.0, 0.0, 90.0, 0.0)
    g3.gspos("ECMO", 1, "ECMA", ymi, 0.0, zmi, irot_ep, "ONLY")
    g3.gspos("ECMO", 1, "ECMB", ymi, 0.0, zmi, irot_ep, "ONLY")

    # Front & back flange cutouts ECFX, ECBX
    g3.gsvolu("ECFX", "TRD1", imedr, [], subsystem="EC")
    c_fh = solver.corners("E grand forwhole", 1)
    g3.gsposp(
        "ECFX",
        1,
        "ECMO",
        0.0,
        0.5 * (c_fh[1][2] + c_fh[2][2]) - zmi,
        0.0,
        0,
        "ONLY",
        [c_fh[3][0], c_fh[7][0], 0.5 * (c_fh[1][2] - c_fh[2][2]), 0.5 * (c_fh[1][1] - c_fh[5][1])],
    )

    g3.gsvolu("ECBX", "TRD1", imedr, [], subsystem="EC")
    c_bh = solver.corners("E grand backhole", 1)
    ecbx_placed = g3.gsposp(
        "ECBX",
        1,
        "ECMO",
        0.0,
        0.5 * (c_bh[1][2] + c_bh[2][2]) - zmi,
        0.0,
        0,
        "ONLY",
        [c_bh[3][0], c_bh[7][0], 0.5 * abs(c_bh[2][2] - c_bh[1][2]), 0.5 * (c_bh[1][1] - c_bh[5][1])],
    )

    # ECIN internal petal box
    c_ein = solver.corners("E grand internal", 1)
    x1_ne = c_ein[3][0]
    y2_ne = c_ein[1][2]
    z11_ne = -c_ein[1][1]

    med_cav = g3.gstmed(
        g3.iagmed + 1, "EC LEFT PASSIVE MIX$", mats.iemcav, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    g3.gsvolu(
        "ECIN",
        "TRD1",
        med_cav,
        [c_ein[3][0], c_ein[7][0], 0.5 * (c_ein[1][2] - c_ein[2][2]), 0.5 * (c_ein[1][1] - c_ein[5][1])],
        subsystem="EC",
    )
    g3.gspos(
        "ECIN",
        1,
        "ECMO",
        0.0,
        0.5 * (c_ein[1][2] + c_ein[2][2]) - zmi,
        -0.5 * (c_ein[1][1] + c_ein[5][1]) - ymi,
        0,
        "ONLY",
    )
    ymi = -0.5 * (c_ein[1][1] + c_ein[5][1])
    zmi = 0.5 * (c_ein[1][2] + c_ein[2][2])

    # Resin pressure bag ECRB
    med_rb = g3.gstmed(
        g3.iagmed + 1, "EC ENDCAP RESINE BAG$", mats.iemarb, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 0.2
    )
    c_rb = solver.corners("E grand resinbag", 1)
    y1_ne = c_rb[1][2]
    g3.gsvolu(
        "ECRB",
        "TRD1",
        med_rb,
        [c_rb[3][0], c_rb[7][0], 0.5 * (c_rb[1][2] - c_rb[2][2]), 0.5 * (c_rb[1][1] - c_rb[5][1])],
        subsystem="EC",
    )
    g3.gspos("ECRB", 1, "ECIN", 0.0, 0.5 * (c_rb[1][2] + c_rb[2][2]) - zmi, 0.0, 0, "ONLY")

    # Endcap stacks 0, 1, 2, 3 and Alu separators ECSP
    imst1 = g3.gstmed(
        g3.iagmed + 1, "EC STACK 1+2 ENDCAP$", mats.iemc12, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0
    )
    med_sp = g3.gstmed(
        g3.iagmed + 1, "ALU STACK SEPARATOR $", 9, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    g3.gsvolu("ECSP", "TRD1", med_sp, [], subsystem="EC")

    med_s0 = g3.gstmed(
        g3.iagmed + 1, "EC STACK 0 ENDCAP$", mats.iemcs0, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    g3.gsvolu("ECS0", "TRD1", med_s0, [], subsystem="EC")
    g3.gsvolu("EDS0", "TRD1", med_s0, [], subsystem="EC")
    _place_endcap_split_stack(g3, "ECS0", "EDS0", solver.corners("E stack0", 1), ymi, zmi)

    g3.gsvolu("ECS1", "TRD1", imst1, [], subsystem="EC")
    g3.gsvolu("EDS1", "TRD1", imst1, [], subsystem="EC")
    z1_st1, z2_st1 = _place_endcap_split_stack(g3, "ECS1", "EDS1", solver.corners("E stack1 prime", 1), ymi, zmi)

    _place_endcap_split_stack(
        g3, "ECSP", "ECSP", solver.corners("E Alu layer 1", 1), ymi, zmi, copy_inner=1, copy_outer=2, z_override=(z1_st1, z2_st1)
    )

    g3.gsvolu("ECS2", "TRD1", imst1, [], subsystem="EC")
    g3.gsvolu("EDS2", "TRD1", imst1, [], subsystem="EC")
    _place_endcap_split_stack(g3, "ECS2", "EDS2", solver.corners("E stack2", 1), ymi, zmi)

    _place_endcap_split_stack(
        g3, "ECSP", "ECSP", solver.corners("E Alu layer 2", 1), ymi, zmi, copy_inner=3, copy_outer=4, z_override=(z1_st1, z2_st1)
    )

    med_s3 = g3.gstmed(
        g3.iagmed + 1, "EC STACK 3 ENDCAP$", mats.iemcs3, 1, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 0.5
    )
    g3.gsvolu("ECS3", "TRD1", med_s3, [], subsystem="EC")
    g3.gsvolu("EDS3", "TRD1", med_s3, [], subsystem="EC")
    c_es3 = solver.corners("E stack3", 1)
    z22_ne = -c_es3[1][1]
    _place_endcap_split_stack(g3, "ECS3", "EDS3", c_es3, ymi, zmi)

    for sname in ("ECS0", "ECS1", "ECS2", "ECS3", "EDS0", "EDS1", "EDS2", "EDS3"):
        g3.mark_sensitive(sname, "calorimeter")

    # Narrow-end heavy passive material ECNE
    med_bav = g3.gstmed(
        g3.iagmed + 1, "EC NARROW PASSIVMIX$", mats.iembav, 0, iagfld, g3.field_kg, 20.0, 0.5, 0.1, 0.02, 0.05
    )
    dy_ne = 0.5 * (y2_ne - y1_ne)
    dz_ne = 0.5 * (z22_ne - z11_ne)
    if dy_ne > 0.0 and dz_ne > 0.0:
        g3.gsvolu("ECNE", "TRD1", med_bav, [x1_ne, x1_ne, dy_ne, dz_ne], subsystem="EC")
        g3.gspos("ECNE", 1, "ECIN", 0.0, 0.5 * (y1_ne + y2_ne) - zmi, 0.5 * (z22_ne + z11_ne) - ymi, 0, "ONLY")

    # Passive cables, TPC feet, electronics boxes, and petal support (agecpm.F IFL=1)
    _build_ecal_passive_endcap(store, g3, mats, rlim, zlim, egriec, alrmax, alzmax, ecbx_placed)
    return mats
