"""Faithful Python port of ALEPH Muon Chambers geometry (``gal309/geom/agmuch.F``).

Reads muon chamber layout directly from ADBSCONS BOS banks
(``MBAG``, ``MBSG``, ``MBTG``, ``MMAG``, ``MMSG``, ``MMTG``, ``MECG``, ``MESG``, ``METG``)
and constructs:
- Barrel: inner layer ``MUB1`` (placed inside ``HBAR``) + outer layer ``MUB2`` (12 modules in ``MUBO``).
- Middle-angle: inner ``MUM1`` (in ``MMIA``/``MMBA``/``MMIB``/``MMBB``) + outer ``MUM2`` (in ``MMOA``/``MMOB``).
- Endcaps: inner ``MUC1`` (in ``MCIA``/``MCIB``) + outer ``MUC2`` (in ``MCOA``/``MCOB``).
All six active chamber volumes (``MUB1``, ``MUB2``, ``MUM1``, ``MUM2``, ``MUC1``, ``MUC2``)
are marked sensitive (``tracker``).
"""

from __future__ import annotations

import math

from .bos_daf import BosBankStore
from .geant3_builder import Geant3Builder

RADEG = 180.0 / math.pi
PIBY6 = math.pi / 6.0

NMMIN = 10
NMMOU = 9
IMMBT = 9
NMCIN = 4
NMCOU = 4
ANGM1 = -55.0
ANGM2 = 235.0


def compute_muon_limits(
    store: BosBankStore, run_number: int, alrmax: float
) -> tuple[float | None, float | None]:
    """Return ``(rmin_middle_angle, zin_endcap)`` (cm) matching ``agchck.F`` lines 295–315."""
    mmag = store.algtdb("MMAG", max(1, run_number))
    mmsg = store.algtdb("MMSG", max(1, run_number))
    mecg = store.algtdb("MECG", max(1, run_number))
    mesg = store.algtdb("MESG", max(1, run_number))
    if any(b is None for b in (mmag, mmsg, mecg, mesg)):
        return None, None
    assert mmag is not None and mmsg is not None and mecg is not None and mesg is not None

    nslot = mmag.itabl(1, 5)  # JMMANS = 5
    rmin = alrmax
    for i in range(1, min(nslot, mmsg.nrow) + 1):
        rc = mmsg.rtabl(i, 16)  # JMMSRC = 16
        if rc <= alrmax:
            rmin = min(rmin, rc)

    zin = mesg.rtabl(1, 7) - mecg.rtabl(1, 6)  # JMESZC=7, JMECZI=6
    return rmin, zin


def build_muon(
    store: BosBankStore,
    g3: Geant3Builder,
    run_number: int,
    rlim: dict[int, float],
    zlim: dict[int, float],
    *,
    alrmax: float = 650.0,
    alzmax: float = 600.0,
) -> bool:
    """Exact port of ``gal309/geom/agmuch.F`` (+ ``ageome.F`` ``MUON`` envelope)."""
    key = max(1, run_number)
    mbag = store.algtdb("MBAG", key)
    mbsg = store.algtdb("MBSG", key)
    mbtg = store.algtdb("MBTG", key)
    mmag = store.algtdb("MMAG", key)
    mmsg = store.algtdb("MMSG", key)
    mmtg = store.algtdb("MMTG", key)
    mecg = store.algtdb("MECG", key)
    mesg = store.algtdb("MESG", key)
    metg = store.algtdb("METG", key)
    if any(b is None for b in (mbag, mbsg, mbtg, mmag, mmsg, mmtg, mecg, mesg, metg)):
        return False
    assert (
        mbag is not None and mbsg is not None and mbtg is not None
        and mmag is not None and mmsg is not None and mmtg is not None
        and mecg is not None and mesg is not None and metg is not None
    )

    # Overall MUON envelope inside ALEF (ageome.F)
    med_muon_env = g3.gstmed(g3.iagmed + 1, "MUON       REGION$", 15, 0, 0, g3.field_kg, 20.0, 0.5, 0.1, 0.1, 1.0)
    pcon_muon = [
        0.0, 360.0, 6.0,
        -alzmax, rlim[4], alrmax,
        -zlim[4], rlim[4], alrmax,
        -zlim[4] + 0.01, rlim[8], alrmax,
        zlim[4] - 0.01, rlim[8], alrmax,
        zlim[4], rlim[4], alrmax,
        alzmax, rlim[4], alrmax,
    ]
    g3.gsvolu("MUON", "PCON", med_muon_env, pcon_muon, subsystem="MU")
    g3.gspos("MUON", 1, "ALEF", 0.0, 0.0, 0.0, 0, "ONLY")

    # Active muon chamber medium (sensitive air / gas, outside magnetic field)
    med_sens = g3.gstmed(g3.iagmed + 1, "MUON SENSITIVE GAS $", 15, 1, 0, g3.field_kg, 10.0, 0.05, 0.2, 1.0, 0.1)
    imdin = 2  # Air outside magnetic field

    # ------------------------------------------------------------------
    # 1. BARREL MUON CHAMBERS (MUB1 inside HBAR, MUB2 in MUBO)
    # ------------------------------------------------------------------
    thckb = mbag.rtabl(1, 6)   # JMBATH
    flmb = mbag.rtabl(1, 7)    # JMBALE
    g3.gsvolu("MUB1", "BOX", med_sens, [0.5 * mbtg.rtabl(1, 6), 0.5 * flmb, 0.5 * thckb], subsystem="MU")
    g3.mark_sensitive("MUB1", "tracker")

    irot_b1 = g3.gsrotm(g3.iagrot + 1, 90.0, 90.0, 0.0, 0.0, 90.0, 0.0)
    if "HBAR" in g3.volumes:
        g3.gspos("MUB1", 1, "HBAR", mbag.rtabl(1, 8), 0.0, 0.0, irot_b1, "ONLY")

    # Outer barrel envelope MUBO inside MUON
    g3.gsvolu("MUBO", "TUBE", imdin, [rlim[8], alrmax, 0.5 * flmb], subsystem="MU")
    g3.gspos("MUBO", 1, "MUON", 0.0, 0.0, 0.0, 0, "ONLY")

    g3.gsvolu("MUB2", "BOX", med_sens, [], subsystem="MU")
    iagfhb = g3.iagrot + 1
    for n in range(12):
        phid = n * 30.0
        g3.gsrotm(g3.iagrot + 1, 90.0, phid + 90.0, 0.0, 0.0, 90.0, phid)

    nslop = -1
    rin_b2 = mbag.rtabl(1, 9)  # JMBAR2
    for i in range(18, min(35, mbsg.nrow + 1)):
        nslot = mbsg.itabl(i, 5)  # JMBSVO
        if nslot == nslop:
            continue
        nslop = nslot
        phi = (nslot - 1) * PIBY6
        delta = 0.0 if nslot == 4 else mbsg.rtabl(i, 8)  # JMBSDE
        cosp, sinp = math.cos(phi), math.sin(phi)
        x = rin_b2 * cosp - delta * sinp
        y = rin_b2 * sinp + delta * cosp
        itype = mbsg.itabl(i, 14)  # JMBSK2
        if itype == 8:
            itype = 5
        dx = 0.5 * mbtg.rtabl(itype, 6)  # JMBTRB
        ir = iagfhb + nslot - 1
        g3.gsposp("MUB2", nslot, "MUBO", x, y, 0.0, ir, "ONLY", [dx, 0.5 * flmb, 0.5 * thckb])
    g3.mark_sensitive("MUB2", "tracker")

    # ------------------------------------------------------------------
    # 2. INTERMEDIATE ENVELOPES MUEA (+Z) AND MUEB (-Z)
    # ------------------------------------------------------------------
    pcon_mue = [
        0.0, 360.0, 4.0,
        0.5 * flmb, rlim[8], alrmax,
        zlim[4] - 0.01, rlim[8], alrmax,
        zlim[4], rlim[4], alrmax,
        alzmax, rlim[4], alrmax,
    ]
    g3.gsvolu("MUEA", "PCON", imdin, pcon_mue, subsystem="MU")
    g3.gspos("MUEA", 1, "MUON", 0.0, 0.0, 0.0, 0, "ONLY")
    g3.gsvolu("MUEB", "PCON", imdin, pcon_mue, subsystem="MU")
    g3.gspos("MUEB", 1, "MUON", 0.0, 0.0, 0.0, 2, "ONLY")

    # ------------------------------------------------------------------
    # 3. MIDDLE-ANGLE MUON CHAMBERS (MUM1, MUM2)
    # ------------------------------------------------------------------
    thck10 = mmag.rtabl(1, 8)   # JMMATH
    thckm = mmag.rtabl(1, 12)   # JMMATB
    z0plan = mmag.rtabl(1, 6)   # JMMAZ0
    z10pla = mmag.rtabl(1, 11)  # JMMAZ1
    plands = mmag.rtabl(1, 7)   # JMMAPD

    # Side A (+Z) inner/outer middle-angle bounds
    wdsin_a = 0.0
    for i in range(1, NMMIN + 1):
        if i == IMMBT:
            continue
        indvl = mmsg.itabl(i, 23)  # JMMSK2
        wdsin_a = max(wdsin_a, mmtg.rtabl(indvl, 5))  # JMMTZB

    mmin = mmsg.itabl(10, 1)  # JMMSID
    rmnou_a = alrmax
    for i in range(1, NMMOU + 1):
        immrw = mmin + i
        rc = mmsg.rtabl(immrw, 16)
        rin = (rc - z0plan) if (2 <= i <= 6) else (rc + plands + z0plan - thckm)
        rmnou_a = min(rmnou_a, rin)
    rmina = rmnou_a

    g3.gsvolu("MMIA", "TUBS", imdin, [rlim[8], rmina, 0.5 * wdsin_a, ANGM1, ANGM2], subsystem="MU")
    zmmia = 0.5 * (flmb + wdsin_a)
    g3.gspos("MMIA", 1, "MUEA", 0.0, 0.0, zmmia, 0, "ONLY")

    widmo = mesg.rtabl(5, 7) - mecg.rtabl(1, 7) - 0.5 * flmb  # JMESZC=7, JMECZE=7
    g3.gsvolu("MMOA", "TUBS", imdin, [rmina, alrmax, 0.5 * widmo, ANGM1, ANGM2], subsystem="MU")
    zmmoa = 0.5 * (flmb + widmo)
    g3.gspos("MMOA", 1, "MUEA", 0.0, 0.0, zmmoa, 0, "ONLY")

    # Side B (-Z) inner/outer middle-angle bounds
    mmio = mmsg.itabl(19, 1)
    wdsin_b = 0.0
    for i in range(1, NMMIN + 1):
        if i == IMMBT:
            continue
        immrw = mmio + i
        indvl = mmsg.itabl(immrw, 23)
        wdsin_b = max(wdsin_b, mmtg.rtabl(indvl, 5))

    mmioi = mmsg.itabl(29, 1)
    rmnou_b = alrmax
    for i in range(1, 10):
        immrw = mmioi + i
        rc = mmsg.rtabl(immrw, 16)
        rin = (rc - z0plan) if (2 <= i <= 6) else (rc + plands + z0plan - thckm)
        rmnou_b = min(rmnou_b, rin)
    rminb = rmnou_b

    g3.gsvolu("MMIB", "TUBS", imdin, [rlim[8], rminb, 0.5 * wdsin_b, ANGM1, ANGM2], subsystem="MU")
    zmmib = 0.5 * (flmb + wdsin_b)
    g3.gspos("MMIB", 1, "MUEB", 0.0, 0.0, zmmib, 0, "ONLY")

    g3.gsvolu("MMOB", "TUBS", imdin, [rminb, alrmax, 0.5 * widmo, ANGM1, ANGM2], subsystem="MU")
    zmmob = 0.5 * (flmb + widmo)
    g3.gspos("MMOB", 1, "MUEB", 0.0, 0.0, zmmob, 0, "ONLY")

    # 12 middle-angle rotation matrices
    iagmu = g3.iagrot + 1
    for i in range(12):
        phid = i * 30.0
        g3.gsrotm(g3.iagrot + 1, 0.0, 0.0, 90.0, phid - 90.0, 90.0, phid)

    g3.gsvolu("MUM1", "BOX", med_sens, [], subsystem="MU")
    g3.gsvolu("MUM2", "BOX", med_sens, [], subsystem="MU")

    # Side A inner middle-angle modules
    for i in range(1, NMMIN + 1):
        if i == IMMBT:
            continue
        nslot = mmsg.itabl(i, 21)  # JMMSVO
        phi = (nslot - 1) * PIBY6
        rc = mmsg.rtabl(i, 16)
        rin = ((rc - z0plan) if (2 <= i <= 6) else (rc + plands + z0plan - thckm)) + 0.5 * thckm
        delta = mmsg.rtabl(i, 17)
        cosp, sinp = math.cos(phi), math.sin(phi)
        idvol = mmsg.itabl(i, 23)
        par = [0.5 * mmtg.rtabl(idvol, 5), 0.5 * mmtg.rtabl(idvol, 6), 0.5 * thckm]
        z = mmsg.rtabl(i, 15) - zmmia
        g3.gsposp("MUM1", nslot, "MMIA", rin * cosp - delta * sinp, rin * sinp + delta * cosp, z, iagmu + nslot - 1, "ONLY", par)

    # Bottom module +Z (MMBA)
    nslot = mmsg.itabl(IMMBT, 21)
    phi = (nslot - 1) * PIBY6
    rmmba = mmsg.rtabl(IMMBT, 16) + plands + z10pla - thck10
    rin = rmmba + 0.5 * thck10
    delta = mmsg.rtabl(IMMBT, 17)
    idvol = mmsg.itabl(IMMBT, 23)
    par_ba = [0.5 * mmtg.rtabl(idvol, 5), 0.5 * mmtg.rtabl(idvol, 6), 0.5 * thck10]
    g3.gsvolu("MMBA", "BOX", imdin, par_ba, subsystem="MU")
    g3.gspos("MMBA", 1, "MUEA", rin * math.cos(phi) - delta * math.sin(phi), rin * math.sin(phi) + delta * math.cos(phi), mmsg.rtabl(IMMBT, 15), iagmu + nslot - 1, "ONLY")
    g3.gsposp("MUM1", nslot, "MMBA", 0.0, 0.0, 0.0, 0, "ONLY", par_ba)

    # Side A outer middle-angle modules
    for i in range(1, NMMOU + 1):
        immrw = mmin + i
        nslot = mmsg.itabl(immrw, 21)
        phi = (nslot - 1) * PIBY6
        rc = mmsg.rtabl(immrw, 16)
        rin = ((rc - z0plan) if (2 <= i <= 6) else (rc + plands + z0plan - thckm)) + 0.5 * thckm
        delta = mmsg.rtabl(immrw, 17)
        cosp, sinp = math.cos(phi), math.sin(phi)
        idvol = mmsg.itabl(immrw, 23)
        par = [0.5 * mmtg.rtabl(idvol, 5), 0.5 * mmtg.rtabl(idvol, 6), 0.5 * thckm]
        z = mmsg.rtabl(immrw, 15) - zmmoa
        g3.gsposp("MUM2", nslot, "MMOA", rin * cosp - delta * sinp, rin * sinp + delta * cosp, z, iagmu + nslot - 1, "ONLY", par)

    # Side B inner middle-angle modules
    for i in range(1, NMMIN + 1):
        if i == IMMBT:
            continue
        immrw = mmio + i
        nslot = mmsg.itabl(immrw, 21)
        nphi = 8 - nslot + (nslot // 8) * 12
        phi = (nphi - 1) * PIBY6
        rc = mmsg.rtabl(immrw, 16)
        rin = ((rc - z0plan) if (2 <= i <= 6) else (rc + plands + z0plan - thckm)) + 0.5 * thckm
        delta = -mmsg.rtabl(immrw, 17)
        cosp, sinp = math.cos(phi), math.sin(phi)
        idvol = mmsg.itabl(immrw, 23)
        par = [0.5 * mmtg.rtabl(idvol, 5), 0.5 * mmtg.rtabl(idvol, 6), 0.5 * thckm]
        z = -mmsg.rtabl(immrw, 15) - zmmib
        g3.gsposp("MUM1", nslot, "MMIB", rin * cosp - delta * sinp, rin * sinp + delta * cosp, z, iagmu + nphi - 1, "ONLY", par)

    # Bottom module -Z (MMBB)
    immrw = mmsg.itabl(28, 1)
    nslot = mmsg.itabl(immrw, 21)
    nphi = 8 - nslot + (nslot // 8) * 12
    phi = (nphi - 1) * PIBY6
    rmmbb = mmsg.rtabl(immrw, 16) + plands + z10pla - thck10
    rin = rmmbb + 0.5 * thck10
    delta = -mmsg.rtabl(immrw, 17)
    idvol = mmsg.itabl(immrw, 23)
    par_bb = [0.5 * mmtg.rtabl(idvol, 5), 0.5 * mmtg.rtabl(idvol, 6), 0.5 * thck10]
    g3.gsvolu("MMBB", "BOX", imdin, par_bb, subsystem="MU")
    g3.gspos("MMBB", 1, "MUEB", rin * math.cos(phi) - delta * math.sin(phi), rin * math.sin(phi) + delta * math.cos(phi), -mmsg.rtabl(immrw, 15), iagmu + nphi - 1, "ONLY")
    g3.gsposp("MUM1", nslot, "MMBB", 0.0, 0.0, 0.0, 0, "ONLY", par_bb)

    # Side B outer middle-angle modules
    for i in range(1, NMMOU + 1):
        immrw = mmioi + i
        nslot = mmsg.itabl(immrw, 21)
        nphi = 8 - nslot + (nslot // 8) * 12
        phi = (nphi - 1) * PIBY6
        rc = mmsg.rtabl(immrw, 16)
        rin = ((rc - z0plan) if (2 <= i <= 6) else (rc + plands + z0plan - thckm)) + 0.5 * thckm
        delta = -mmsg.rtabl(immrw, 17)
        cosp, sinp = math.cos(phi), math.sin(phi)
        idvol = mmsg.itabl(immrw, 23)
        par = [0.5 * mmtg.rtabl(idvol, 5), 0.5 * mmtg.rtabl(idvol, 6), 0.5 * thckm]
        z = -mmsg.rtabl(immrw, 15) - zmmob
        g3.gsposp("MUM2", nslot, "MMOB", rin * cosp - delta * sinp, rin * sinp + delta * cosp, z, iagmu + nphi - 1, "ONLY", par)

    g3.mark_sensitive("MUM1", "tracker")
    g3.mark_sensitive("MUM2", "tracker")

    # ------------------------------------------------------------------
    # 4. ENDCAP MUON CHAMBERS (MUC1, MUC2 in MCIA/MCOA/MCIB/MCOB)
    # ------------------------------------------------------------------
    thckc = mecg.rtabl(1, 9)  # JMECTH
    zeo = mesg.rtabl(5, 7) - mecg.rtabl(1, 7)  # JMESZC - JMECZE
    zei = mesg.rtabl(1, 7) - mecg.rtabl(1, 6)  # JMESZC - JMECZI

    wdcia = zeo - zlim[4]
    ymcia = 0.5 * (rmina - rmmba)
    zmcia = zlim[4] + 0.5 * wdcia
    g3.gsvolu("MCIA", "BOX", imdin, [rmina, 0.5 * (rmina + rmmba), 0.5 * wdcia], subsystem="MU")
    g3.gspos("MCIA", 1, "MUEA", 0.0, ymcia, zmcia, 0, "MANY")

    wdcoa = alzmax - zeo
    ymcoa = 0.5 * (alrmax - rmmba)
    zmcoa = zeo + 0.5 * wdcoa
    g3.gsvolu("MCOA", "BOX", imdin, [alrmax, 0.5 * (alrmax + rmmba), 0.5 * wdcoa], subsystem="MU")
    g3.gspos("MCOA", 1, "MUEA", 0.0, ymcoa, zmcoa, 0, "ONLY")

    ymcib = 0.5 * (rminb - rmmbb)
    zmcib = zei + 0.5 * wdcia
    g3.gsvolu("MCIB", "BOX", imdin, [rminb, 0.5 * (rminb + rmmbb), 0.5 * wdcia], subsystem="MU")
    g3.gspos("MCIB", 1, "MUEB", 0.0, ymcib, zmcib, 0, "MANY")

    ymcob = 0.5 * (alrmax - rmmbb)
    zmcob = zeo + 0.5 * wdcoa
    g3.gsvolu("MCOB", "BOX", imdin, [alrmax, 0.5 * (alrmax + rmmbb), 0.5 * wdcoa], subsystem="MU")
    g3.gspos("MCOB", 1, "MUEB", 0.0, ymcob, zmcob, 0, "ONLY")

    irmc1 = g3.gsrotm(g3.iagrot + 1, 90.0, 90.0, 90.0, 180.0, 0.0, 0.0)
    irmc2 = g3.gsrotm(g3.iagrot + 1, 90.0, 270.0, 90.0, 0.0, 0.0, 0.0)

    g3.gsvolu("MUC1", "BOX", med_sens, [], subsystem="MU")
    g3.gsvolu("MUC2", "BOX", med_sens, [], subsystem="MU")

    # +Z inner (MCIA)
    z_ci_a = zei + 0.5 * thckc - zmcia
    for i in range(1, NMCIN + 1):
        xc = mesg.rtabl(i, 5)
        ir = irmc1 if xc < 0.0 else irmc2
        idvol = mesg.itabl(i, 11)
        par = [0.5 * metg.rtabl(idvol, 6), 0.5 * metg.rtabl(idvol, 5), 0.5 * thckc]
        g3.gsposp("MUC1", i, "MCIA", xc, mesg.rtabl(i, 6) - ymcia, z_ci_a, ir, "ONLY", par)

    # +Z outer (MCOA)
    z_co_a = zeo + 0.5 * thckc - zmcoa
    mcin = mesg.itabl(4, 1)
    for i in range(1, NMCOU + 1):
        imcrw = mcin + i
        xc = mesg.rtabl(imcrw, 5)
        ir = irmc1 if xc < 0.0 else irmc2
        idvol = mesg.itabl(imcrw, 11)
        par = [0.5 * metg.rtabl(idvol, 6), 0.5 * metg.rtabl(idvol, 5), 0.5 * thckc]
        g3.gsposp("MUC2", i, "MCOA", xc, mesg.rtabl(imcrw, 6) - ymcoa, z_co_a, ir, "ONLY", par)

    # -Z inner (MCIB)
    z_ci_b = zei + 0.5 * thckc - zmcib
    meio = mesg.itabl(8, 1)
    for i in range(1, NMCIN + 1):
        imcrw = meio + i
        xc = mesg.rtabl(imcrw, 5)
        ir = irmc1 if xc > 0.0 else irmc2
        idvol = mesg.itabl(imcrw, 11)
        par = [0.5 * metg.rtabl(idvol, 6), 0.5 * metg.rtabl(idvol, 5), 0.5 * thckc]
        g3.gsposp("MUC1", i, "MCIB", -xc, mesg.rtabl(imcrw, 6) - ymcib, z_ci_b, ir, "ONLY", par)

    # -Z outer (MCOB)
    z_co_b = zeo + 0.5 * thckc - zmcob
    meioi = mesg.itabl(12, 1)
    for i in range(1, NMCOU + 1):
        imcrw = meioi + i
        xc = mesg.rtabl(imcrw, 5)
        ir = irmc1 if xc > 0.0 else irmc2
        idvol = mesg.itabl(imcrw, 11)
        par = [0.5 * metg.rtabl(idvol, 6), 0.5 * metg.rtabl(idvol, 5), 0.5 * thckc]
        g3.gsposp("MUC2", i, "MCOB", -xc, mesg.rtabl(imcrw, 6) - ymcob, z_co_b, ir, "ONLY", par)

    g3.mark_sensitive("MUC1", "tracker")
    g3.mark_sensitive("MUC2", "tracker")
    return True
