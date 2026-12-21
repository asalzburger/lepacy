"""Faithful Python ports of ALEPH ``AGGEAN`` and Tier-1 placement routines.

Covers:
- ``run_aggean(store, g3, det, setup_code)`` — generic BOS table-driven builder
  matching ``gal309/geom/aggean.F`` (`<D>MAT`, `<D>MIX`, `<D>MEL`, `<D>MMA`,
  `<D>TME`, `<D>VOL`, `<D>PCO`, `<D>POS`, `<D>ROT`).
- ``place_vdet_faces_96`` / ``place_vdet_faces_92`` — exact ports of
  ``agvf96.F`` (LEP2 VDET-II) and ``agvf92.F`` (LEP1 VDET-I) using ``VSLT``,
  ``VDLA``, ``VZPW``, ``VVOL``, and ``VPOS``.
- ``place_scal_92`` — exact port of ``agsi92.F`` using ``SIGO``.
"""

from __future__ import annotations

import math

from .bos_daf import BosBankStore, BosTable
from .geant3_builder import Geant3Builder

RADEG = 180.0 / math.pi
DEGRA = math.pi / 180.0


def run_aggean(
    store: BosBankStore,
    g3: Geant3Builder,
    det: str,
    setup_code: int,
    *,
    is_sensitive_det: bool = False,
) -> dict[str, BosTable | None]:
    """Port of ``gal309/geom/aggean.F`` for 2-letter detector ``det`` (e.g. ``'BP'``, ``'VD'``, ``'IT'``, ``'SI'``)."""
    prefix = det[0].upper()
    sub = det[:2].upper()

    banks: dict[str, BosTable | None] = {}
    for suf in ("MAT", "MIX", "MEL", "MMA", "TME", "GPA", "VOL", "PCO", "POS", "ROT"):
        banks[suf] = store.algtdb(prefix + suf, setup_code)

    jmat = banks["MAT"]
    jmix = banks["MIX"]
    jmel = banks["MEL"]
    jmma = banks["MMA"]
    jtme = banks["TME"]
    jvol = banks["VOL"]
    jpco = banks["PCO"]
    jpos = banks["POS"]
    jrot = banks["ROT"]

    # 1. Additional elementary materials (<D>MAT)
    if jmat is not None:
        for i in range(1, jmat.nrow + 1):
            name = jmat.alstin(i, 1, 4)
            aw = jmat.rtabl(i, 5)
            an = jmat.rtabl(i, 6)
            de = jmat.rtabl(i, 7)
            rl = jmat.rtabl(i, 8)
            al = jmat.rtabl(i, 9)
            g3.gsmate(g3.iagmat + 1, name, aw, an, de, rl, al)

    # 2. Mixtures (<D>MIX + <D>MEL / <D>MMA)
    if jmix is not None:
        for i in range(1, jmix.nrow + 1):
            namx = jmix.alstin(i, 1, 4)
            mtype = jmix.chaint(i, 5).strip()
            mix_dens = jmix.rtabl(i, 6)

            if mtype == "ELEM":
                if jmel is None:
                    raise RuntimeError(f"AGGEAN({det}): {prefix}MEL missing for ELEM mixture '{namx}'")
                aa: list[float] = []
                zz: list[float] = []
                ww: list[float] = []
                for j in range(1, jmel.nrow + 1):
                    if jmel.itabl(j, 1) == i:
                        el_name = jmel.alstin(j, 2, 4)
                        imat = g3.find_material(el_name)
                        m = g3.materials[imat]
                        aa.append(m.a_eff)
                        zz.append(m.z_eff)
                        ww.append(float(jmel.itabl(j, 6)))
                if not aa:
                    raise RuntimeError(f"AGGEAN({det}): no {prefix}MEL rows for '{namx}' (row {i})")
                g3.gsmixt(g3.iagmat + 1, namx, aa, zz, mix_dens, -len(aa), ww)

            elif mtype in ("MATE", "COMP"):
                if jmma is None:
                    raise RuntimeError(f"AGGEAN({det}): {prefix}MMA missing for {mtype} mixture '{namx}'")
                lis: list[int] = []
                eps: list[float] = []
                for j in range(1, jmma.nrow + 1):
                    if jmma.itabl(j, 1) == i:
                        mname = jmma.alstin(j, 2, 4)
                        lis.append(g3.find_material(mname))
                        eps.append(jmma.rtabl(j, 6))
                if not lis:
                    raise RuntimeError(f"AGGEAN({det}): no {prefix}MMA rows for '{namx}' (row {i})")
                _, _, ww_mix, d_mix = g3.agmix(lis, eps)
                if mtype == "MATE":
                    dens = d_mix * mix_dens
                    weights = ww_mix
                else:
                    dens = mix_dens
                    weights = eps
                g3.gsmixt_materials(g3.iagmat + 1, namx, lis, weights, dens)
            else:
                raise RuntimeError(f"AGGEAN({det}): unknown mixture type '{mtype}' for '{namx}'")

    # 3. Tracking media (<D>TME)
    indmed = g3.iagmed
    if jtme is not None:
        for i in range(1, jtme.nrow + 1):
            tname = jtme.alstin(i, 1, 4)
            mname = jtme.alstin(i, 5, 4)
            imat = g3.find_material(mname)
            tmaxfd = jtme.rtabl(i, 9)
            stemax = jtme.rtabl(i, 10)
            deemax = jtme.rtabl(i, 11)
            epsil = jtme.rtabl(i, 12)
            stmin = jtme.rtabl(i, 13)
            isvol = 1 if (jtme.itabl(i, 14) == 1 and is_sensitive_det) else 0
            ifld = jtme.itabl(i, 16) if g3.field_kg != 0.0 else 0
            g3.gstmed(
                g3.iagmed + 1,
                tname,
                imat,
                isvol=isvol,
                ifield=ifld,
                fieldm=g3.field_kg,
                tmaxfd=tmaxfd,
                stemax=stemax,
                deemax=deemax,
                epsil=epsil,
                stmin=stmin,
            )

    # 4. Volumes (<D>VOL + <D>PCO)
    if jvol is not None:
        for i in range(1, jvol.nrow + 1):
            vname = jvol.chaint(i, 1).strip()
            shape = jvol.chaint(i, 2).strip()
            itme_raw = jvol.itabl(i, 3)
            npar = jvol.itabl(i, 4)
            par = [jvol.rtabl(i, 5 + k) for k in range(npar)]

            if shape in ("PCON", "TRAP"):
                if jpco is None:
                    raise RuntimeError(f"AGGEAN({det}): {prefix}PCO missing for {shape} volume '{vname}'")
                for j in range(1, jpco.nrow + 1):
                    if jpco.itabl(j, 1) == i:
                        par.append(jpco.rtabl(j, 2))
                        par.append(jpco.rtabl(j, 3))
                        par.append(jpco.rtabl(j, 4))

            if itme_raw < 0:
                itme = -itme_raw
            elif itme_raw > 0:
                itme = indmed + itme_raw
            else:
                itme = 1

            g3.gsvolu(vname, shape, itme, par, subsystem=sub)

    # 5. Rotations (<D>ROT)
    indrot = g3.iagrot
    if jrot is not None:
        for i in range(1, jrot.nrow + 1):
            g3.gsrotm(
                g3.iagrot + 1,
                jrot.rtabl(i, 1),
                jrot.rtabl(i, 2),
                jrot.rtabl(i, 3),
                jrot.rtabl(i, 4),
                jrot.rtabl(i, 5),
                jrot.rtabl(i, 6),
            )

    # 6. Placements (<D>POS)
    if jpos is not None:
        for i in range(1, jpos.nrow + 1):
            dau = jpos.chaint(i, 1).strip()
            mom = jpos.chaint(i, 2).strip()
            only = jpos.chaint(i, 3).strip() or "ONLY"
            irot_raw = jpos.itabl(i, 4)
            cn = jpos.itabl(i, 5)
            x = jpos.rtabl(i, 6)
            y = jpos.rtabl(i, 7)
            z = jpos.rtabl(i, 8)
            if irot_raw < 0:
                irot = -irot_raw
            elif irot_raw > 0:
                irot = indrot + irot_raw
            else:
                irot = 0
            g3.gspos(dau, cn, mom, x, y, z, irot, only)

    return banks


# ----------------------------------------------------------------------
# VDET face placement helpers (port of aleph316/vdes + agvf96.F / agvf92.F)
# ----------------------------------------------------------------------
def _load_vdet_face_geometry(
    store: BosBankStore, vd_setup: int
) -> list[tuple[float, float, float, float]]:
    """Return ``[(phi_rad, x_cm, y_cm, z_cm), ...]`` for every VDET face slot.

    Exact port of ``VDAFRD`` + ``VDETGI`` + ``VPHIFC`` + ``VXYZFC`` from
    ``aleph316/vdes/``.
    """
    vdla = store.algtdb("VDLA", vd_setup)
    vslt = store.algtdb("VSLT", vd_setup)
    vzpw = store.algtdb("VZPW", vd_setup)
    if vdla is None or vslt is None or vzpw is None:
        raise RuntimeError(f"Missing VDET geometry banks (VDLA/VSLT/VZPW) for setup {vd_setup}")

    # Layer radius, tilt angle (rad), and orientation flag (1 -> +pi)
    layers: dict[int, tuple[float, float, int]] = {}
    for ilay in range(1, vdla.nrow + 1):
        layers[ilay] = (vdla.rtabl(ilay, 1), vdla.rtabl(ilay, 2), vdla.itabl(ilay, 3))

    # Face center z = midway between first and last wafer along z
    wafer_z = [vzpw.rtabl(r, 1) for r in range(1, vzpw.nrow + 1)]
    z_center = 0.5 * (wafer_z[0] + wafer_z[-1])

    faces: list[tuple[float, float, float, float]] = []
    for jfac in range(1, vslt.nrow + 1):
        ilay = vslt.itabl(jfac, 1)
        phioff = vslt.rtabl(jfac, 2)
        rw, watilt, iorien = layers[ilay]

        # VPHIFC: face normal in +c direction
        phi = phioff + math.pi if iorien == 1 else phioff
        if phi > 2.0 * math.pi:
            phi -= 2.0 * math.pi

        # VDETGI: wafer center in ALEPH xy plane
        ywaf = rw * math.tan(watilt)
        xcen = rw * math.cos(phioff) + ywaf * math.sin(phioff)
        ycen = rw * math.sin(phioff) - ywaf * math.cos(phioff)
        faces.append((phi, xcen, ycen, z_center))

    return faces


def _accumulate_vpos_offset(vpos: BosTable, start_vol: str, stop_vol: str, coord_col: int) -> float:
    """Walk parent chain in ``VPOS`` from ``start_vol`` up to ``stop_vol``, summing ``coord_col``."""
    vol = start_vol
    acc = 0.0
    for _ in range(32):
        if vol == stop_vol:
            return acc
        found = False
        for r in range(1, vpos.nrow + 1):
            if vpos.chaint(r, 1).strip() == vol:
                vol = vpos.chaint(r, 2).strip()
                acc += vpos.rtabl(r, coord_col)
                found = True
                break
        if not found:
            raise RuntimeError(f"VPOS parent chain from '{start_vol}' did not reach '{stop_vol}'")
    raise RuntimeError(f"VPOS cycle while walking from '{start_vol}' to '{stop_vol}'")


def place_vdet_faces_96(
    store: BosBankStore,
    g3: Geant3Builder,
    vd_setup: int,
    vvol: BosTable,
    vpos: BosTable,
) -> int:
    """Exact port of ``gal309/geom/agvf96.F`` (LEP2 VDET-II, 1996–2000)."""
    xvfsi = _accumulate_vpos_offset(vpos, "VSWA", "VFSI", 6)
    zveps = _accumulate_vpos_offset(vpos, "VEPS", "VFSI", 8)

    vfsix = vfsiz = xvfpb = voupx = xvoup = xvoke = vokez = xvmeo = zvmeo = xvopi = zvopi = 0.0
    for r in range(1, vvol.nrow + 1):
        vname = vvol.chaint(r, 1).strip()
        if vname == "VFSI":
            vfsix = vvol.rtabl(r, 5)
            vfsiz = vvol.rtabl(r, 7)
        elif vname == "VFPB":
            xvfpb = vfsix + vvol.rtabl(r, 5)
        elif vname == "VOUP":
            voupx = vvol.rtabl(r, 5)
            xvoup = vfsix + voupx
        elif vname == "VOKE":
            vokex = vvol.rtabl(r, 5)
            xvoke = vfsix + 2.0 * voupx + vokex
            vokez = vvol.rtabl(r, 7)
        elif vname == "VMEO":
            xvmeo = vfsix + vvol.rtabl(r, 5)
            zvmeo = vfsiz - vvol.rtabl(r, 7)
        elif vname == "VOPI":
            vopix = vvol.rtabl(r, 5)
            vopiz = vvol.rtabl(r, 7)
            xvopi = vfsix + 2.0 * voupx + vopix
            zvopi = vokez + vopiz

    faces = _load_vdet_face_geometry(store, vd_setup)
    for ifac, (phi, x, y, z) in enumerate(faces, start=1):
        rotan = phi * RADEG
        if rotan > 360.0:
            rotan -= 360.0
        rota2 = rotan + 90.0
        if rota2 > 360.0:
            rota2 -= 360.0
        irot1 = g3.gsrotm(g3.iagrot + 1, 90.0, rotan, 90.0, rota2, 0.0, 0.0)

        cphi = math.cos(phi)
        sphi = math.sin(phi)

        # VFSI
        g3.gspos("VFSI", ifac, "VDET", x - xvfsi * cphi, y - xvfsi * sphi, z, irot1, "ONLY")
        # VFPB (two ends)
        xxs = x - (xvfsi - xvfpb) * cphi
        yys = y - (xvfsi - xvfpb) * sphi
        g3.gspos("VFPB", 2 * ifac - 1, "VDET", xxs, yys, z + zveps, irot1, "ONLY")
        g3.gspos("VFPB", 2 * ifac, "VDET", xxs, yys, z - zveps, irot1, "ONLY")
        # VOUP
        g3.gspos("VOUP", ifac, "VDET", x - (xvfsi + xvoup) * cphi, y - (xvfsi + xvoup) * sphi, z, irot1, "ONLY")
        # VOKE
        g3.gspos("VOKE", ifac, "VDET", x - (xvfsi + xvoke) * cphi, y - (xvfsi + xvoke) * sphi, z, irot1, "MANY")
        # VOPI (two ends)
        xxs = x - (xvfsi + xvopi) * cphi
        yys = y - (xvfsi + xvopi) * sphi
        g3.gspos("VOPI", 2 * ifac - 1, "VDET", xxs, yys, z - zvopi, irot1, "MANY")
        g3.gspos("VOPI", 2 * ifac, "VDET", xxs, yys, z + zvopi, irot1, "MANY")
        # VMEO (two ends, second flipped 180 deg around X)
        xxs = x - (xvfsi + xvmeo) * cphi
        yys = y - (xvfsi + xvmeo) * sphi
        g3.gspos("VMEO", 2 * ifac - 1, "VDET", xxs, yys, z - zvmeo, irot1, "ONLY")
        rota2_flip = rotan + 270.0
        if rota2_flip > 360.0:
            rota2_flip -= 360.0
        irot2 = g3.gsrotm(g3.iagrot + 1, 90.0, rotan, 90.0, rota2_flip, 180.0, 0.0)
        g3.gspos("VMEO", 2 * ifac, "VDET", xxs, yys, z + zvmeo, irot2, "ONLY")

    return len(faces)


def place_vdet_faces_92(
    store: BosBankStore,
    g3: Geant3Builder,
    vd_setup: int,
    vpos: BosTable,
) -> int:
    """Exact port of ``gal309/geom/agvf92.F`` (LEP1 VDET-I, 1991–1995)."""
    xvdbx = _accumulate_vpos_offset(vpos, "VDWA", "VDBX", 6)
    xvdb2 = -0.311785

    faces = _load_vdet_face_geometry(store, vd_setup)
    for ifac, (phi, x, y, z) in enumerate(faces, start=1):
        rotan = phi * RADEG
        if rotan > 360.0:
            rotan -= 360.0
        rota2 = rotan + 90.0
        if rota2 > 360.0:
            rota2 -= 360.0
        irot = g3.gsrotm(g3.iagrot + 1, 90.0, rotan, 90.0, rota2, 0.0, 0.0)

        cphi = math.cos(phi)
        sphi = math.sin(phi)
        xx = x - xvdbx * cphi
        yy = y - xvdbx * sphi
        g3.gspos("VDBX", ifac, "VDET", xx, yy, z, irot, "ONLY")
        g3.gspos("VDB2", ifac, "VDET", xx + xvdb2 * cphi, yy + xvdb2 * sphi, z, irot, "ONLY")

    return len(faces)


# ----------------------------------------------------------------------
# SCAL crystal & ceramic placement (port of gal309/geom/agsi92.F)
# ----------------------------------------------------------------------
def place_scal_92(store: BosBankStore, g3: Geant3Builder, run_number: int) -> int:
    """Exact port of ``gal309/geom/agsi92.F`` using ``SIGO`` keyed by ``run_number``."""
    sigo = store.algtdb("SIGO", run_number)
    if sigo is None:
        raise RuntimeError(f"SIGO bank missing for run {run_number}")

    npbnsi = sigo.itabl(1, 3)   # JSIGNP = 3 (32 phi bins)
    nzbnsi = sigo.itabl(1, 4)   # JSIGNZ = 4 (12 z layers)
    zwidsi = sigo.rtabl(1, 11)  # JSIGZW = 11
    zwlasi = sigo.rtabl(1, 13)  # JSIGZ2 = 13
    zwfrsi = sigo.rtabl(1, 14)  # JSIGZF = 14
    ovlpsi = sigo.rtabl(1, 16)  # JSIGOV = 16

    deltot = zwfrsi + (nzbnsi - 1) * zwidsi + zwlasi
    dsil0 = 2.0 * 360.0 / float(npbnsi)
    irot_mod = (g3.iagrot - 1, 0, g3.iagrot)

    z = 0.5 * (deltot - zwidsi - 2.0 * zwlasi)
    for i in range(nzbnsi - 1, 0, -1):
        ir = irot_mod[(i - 1) % 3]
        g3.gspos("SMOD", i, "SACT", 0.0, 0.0, z, ir, "ONLY")
        z -= zwidsi

    oo = ovlpsi / math.sin(0.5 * dsil0 * DEGRA)
    alsil = 0.5 * dsil0
    ir = 0
    for i in range(1, 9):
        j = 2 * (i - 1) + 1
        k = 2 * i
        xsil = -oo * math.cos(alsil * DEGRA)
        ysil = -oo * math.sin(alsil * DEGRA)
        g3.gspos("SKAP", j, "SSN1", xsil, ysil, 0.0, ir, "ONLY")
        g3.gspos("SCRM", j, "SSN2", 0.0, 0.0, 0.0, ir, "ONLY")

        dsil = dsil0 * (2 * i - 1)
        ir = g3.gsrotm(g3.iagrot + 1, 90.0, dsil, 90.0, 90.0 + dsil, 0.0, 0.0)
        alsil += dsil0
        xsil = -oo * math.cos(alsil * DEGRA)
        ysil = -oo * math.sin(alsil * DEGRA)
        g3.gspos("SKAP", k, "SSN2", xsil, ysil, 0.0, ir, "ONLY")
        g3.gspos("SCRM", k, "SSN3", 0.0, 0.0, 0.0, ir, "ONLY")

        if i < 8:
            dsil = 2.0 * i * dsil0
            ir = g3.gsrotm(g3.iagrot + 1, 90.0, dsil, 90.0, 90.0 + dsil, 0.0, 0.0)
            alsil += dsil0

    return nzbnsi
