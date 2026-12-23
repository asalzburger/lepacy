"""GEANT3 ZEBRA ``INIT`` structure decoder (``JMATE``, ``JTMED``, ``JROTM``, ``JVOLUM``, ``JSET``).

Translates decoded CERNLIB ZEBRA stores from ``zebra_fz.py`` into clean Python
dataclasses and canonical LEPacy solid primitives (mm / rad), including full
``GSPOSP`` parameterized placements, ``GSDVN``/``GSDVT`` divisions, ``PARA`` ->
``trap`` lowering, and twisted ``GTRA`` -> ``arb8`` lowering.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .zebra_fz import ZebraBank, ZebraStore, word_to_float, word_to_str, words_to_str

CM_TO_MM = 10.0
DEG_TO_RAD = math.pi / 180.0

G3_SHAPE_NAMES: dict[int, str] = {
    1: "BOX",
    2: "TRD1",
    3: "TRD2",
    4: "TRAP",
    5: "TUBE",
    6: "TUBS",
    7: "CONE",
    8: "CONS",
    9: "SPHE",
    10: "PARA",
    11: "PGON",
    12: "PCON",
    13: "ELTU",
    14: "HYPE",
    28: "GTRA",
    29: "CTUB",
}

Z_TO_SYMBOL: dict[int, str] = {
    1: "H", 2: "He", 3: "Li", 4: "Be", 5: "B", 6: "C", 7: "N", 8: "O", 9: "F", 10: "Ne",
    11: "Na", 12: "Mg", 13: "Al", 14: "Si", 15: "P", 16: "S", 17: "Cl", 18: "Ar", 19: "K", 20: "Ca",
    21: "Sc", 22: "Ti", 23: "V", 24: "Cr", 25: "Mn", 26: "Fe", 27: "Co", 28: "Ni", 29: "Cu", 30: "Zn",
    31: "Ga", 32: "Ge", 33: "As", 34: "Se", 35: "Br", 36: "Kr", 37: "Rb", 38: "Sr", 39: "Y", 40: "Zr",
    41: "Nb", 42: "Mo", 43: "Tc", 44: "Ru", 45: "Rh", 46: "Pd", 47: "Ag", 48: "Cd", 49: "In", 50: "Sn",
    51: "Sb", 52: "Te", 53: "I", 54: "Xe", 55: "Cs", 56: "Ba", 57: "La", 58: "Ce", 59: "Pr", 60: "Nd",
    61: "Pm", 62: "Sm", 63: "Eu", 64: "Gd", 65: "Tb", 66: "Dy", 67: "Ho", 68: "Er", 69: "Tm", 70: "Yb",
    71: "Lu", 72: "Hf", 73: "Ta", 74: "W", 75: "Re", 76: "Os", 77: "Ir", 78: "Pt", 79: "Au", 80: "Hg",
    81: "Tl", 82: "Pb", 83: "Bi", 84: "Po", 85: "At", 86: "Rn", 87: "Fr", 88: "Ra", 89: "Ac", 90: "Th",
    91: "Pa", 92: "U",
}


@dataclass
class G3Material:
    mate_id: int
    name: str
    a: float
    z: float
    density_g_cm3: float
    radlen_mm: float | None
    intlen_mm: float | None
    components: list[tuple[float, float, float]] = field(default_factory=list)  # (a, z, weight_frac)


@dataclass
class G3TrackingMedium:
    tmed_id: int
    name: str
    mate_id: int
    isvol: int
    ifield: int
    field_max_t: float
    tmaxfd_deg: float
    stemax_mm: float
    deemax: float
    epsil_mm: float
    stmin_mm: float


@dataclass
class G3Placement:
    child_vol_idx: int  # 1-based GEANT3 volume index
    copy_no: int
    rot_id: int
    tx_cm: float
    ty_cm: float
    tz_cm: float
    only: bool
    override_params_cm: list[float] | None = None


@dataclass
class G3Division:
    iaxis: int  # 1=X/R, 2=Y/PHI, 3=Z
    child_vol_idx: int  # 1-based GEANT3 volume index
    ndiv: int
    c0: float  # cm (cartesian/z) or deg (phi)
    step: float  # cm (cartesian/z) or deg (phi)


@dataclass
class G3Volume:
    vol_idx: int  # 1-based GEANT3 volume index
    name: str
    ish: int
    tmed_id: int
    params_cm: list[float]
    placements: list[G3Placement] = field(default_factory=list)
    division: G3Division | None = None


@dataclass
class G3Geometry:
    materials: dict[int, G3Material]
    media: dict[int, G3TrackingMedium]
    rotations: dict[int, tuple[float, ...]]  # row-major 3x3 (p_master = R * p_local + t)
    volumes: dict[int, G3Volume]
    vol_idx_by_name: dict[str, int]
    sets: dict[str, list[str]]  # set_name -> list of sensitive volume names


def parse_jmate(store: ZebraStore) -> dict[int, G3Material]:
    top = store.entry_bank()
    materials: dict[int, G3Material] = {}
    for mate_id, link in enumerate(top.links, start=1):
        if link == 0:
            continue
        mb = store.bank(link)
        if mb is None or mb.nd < 10:
            continue
        name = mb.data_str(0, 5) or f"MAT_{mate_id}"
        a = mb.data_float(5)
        z = mb.data_float(6)
        dens = mb.data_float(7)
        radl_cm = mb.data_float(8)
        absl_cm = mb.data_float(9)
        nmix = mb.data_fint(10) if mb.nd > 10 else 1
        radl_mm = radl_cm * CM_TO_MM if radl_cm > 0 else None
        absl_mm = absl_cm * CM_TO_MM if absl_cm > 0 else None

        comps: list[tuple[float, float, float]] = []
        if nmix > 1 and len(mb.links) >= 5 and mb.links[4] != 0:
            mixb = store.bank(mb.links[4])
            if mixb is not None and mixb.nd >= 3 * nmix:
                a_list = [mixb.data_float(k) for k in range(nmix)]
                z_list = [mixb.data_float(nmix + k) for k in range(nmix)]
                w_list = [mixb.data_float(2 * nmix + k) for k in range(nmix)]
                wsum = sum(w for w in w_list if w > 0)
                if wsum > 0:
                    for ca, cz, cw in zip(a_list, z_list, w_list):
                        if cw > 0 and cz >= 1.0:
                            comps.append((ca, cz, cw / wsum))

        materials[mate_id] = G3Material(
            mate_id=mate_id,
            name=name,
            a=a,
            z=z,
            density_g_cm3=dens,
            radlen_mm=radl_mm,
            intlen_mm=absl_mm,
            components=comps,
        )
    return materials


def parse_jtmed(store: ZebraStore) -> dict[int, G3TrackingMedium]:
    top = store.entry_bank()
    media: dict[int, G3TrackingMedium] = {}
    for tmed_id, link in enumerate(top.links, start=1):
        if link == 0:
            continue
        tb = store.bank(link)
        if tb is None or tb.nd < 14:
            continue
        name = tb.data_str(0, 5) or f"TMED_{tmed_id}"
        media[tmed_id] = G3TrackingMedium(
            tmed_id=tmed_id,
            name=name,
            mate_id=tb.data_fint(5),
            isvol=tb.data_fint(6),
            ifield=tb.data_fint(7),
            field_max_t=tb.data_float(8) * 0.1,  # kG -> T
            tmaxfd_deg=tb.data_float(9),
            stemax_mm=tb.data_float(10) * CM_TO_MM,
            deemax=tb.data_float(11),
            epsil_mm=tb.data_float(12) * CM_TO_MM,
            stmin_mm=tb.data_float(13) * CM_TO_MM,
        )
    return media


def parse_jrotm(store: ZebraStore) -> dict[int, tuple[float, ...]]:
    """Decode GEANT3 ``JROTM`` matrices into row-major 3x3 (p_master = R * p_local)."""
    top = store.entry_bank()
    rotations: dict[int, tuple[float, ...]] = {}
    for rot_id, link in enumerate(top.links, start=1):
        if link == 0:
            continue
        rb = store.bank(link)
        if rb is None or rb.nd < 9:
            continue
        # GEANT3 stores R in Fortran column-major order:
        # col0 = (m[0], m[1], m[2]), col1 = (m[3], m[4], m[5]), col2 = (m[6], m[7], m[8]).
        # Transpose into row-major (r00, r01, r02, r10, r11, r12, r20, r21, r22).
        m = [rb.data_float(k) for k in range(9)]
        rotations[rot_id] = (
            m[0], m[3], m[6],
            m[1], m[4], m[7],
            m[2], m[5], m[8],
        )
    return rotations


def parse_jset(store: ZebraStore) -> dict[str, list[str]]:
    """Decode GEANT3 ``JSET`` sensitive detector sets and their sensitive volume names."""
    top = store.entry_bank()
    sets: dict[str, list[str]] = {}
    for idx, link in enumerate(top.links):
        if link == 0 or idx >= top.nd:
            continue
        sname = word_to_str(top.data[idx]).strip()
        sb = store.bank(link)
        if sb is None:
            continue
        vols = [word_to_str(w).strip() for w in sb.data if word_to_str(w).strip()]
        sets[sname] = vols
    return sets


def parse_jvolum(store: ZebraStore) -> tuple[dict[int, G3Volume], dict[str, int]]:
    top = store.entry_bank()
    volumes: dict[int, G3Volume] = {}
    by_name: dict[str, int] = {}

    for idx0, link in enumerate(top.links):
        vol_idx = idx0 + 1
        if link == 0 or idx0 >= top.nd:
            continue
        vname = word_to_str(top.data[idx0]).strip()
        vb = store.bank(link)
        if vb is None or vb.nd < 6:
            continue
        ish = vb.data_fint(1)
        nin = vb.data_fint(2)
        tmed_id = vb.data_fint(3)
        npar = vb.data_fint(4)
        params = [vb.data_float(6 + k) for k in range(min(npar, max(0, vb.nd - 6)))]

        placements: list[G3Placement] = []
        division: G3Division | None = None

        if nin > 0:
            for j in range(min(nin, len(vb.links))):
                clink = vb.links[j]
                if clink == 0:
                    continue
                cb = store.bank(clink)
                if cb is None or cb.nd < 8:
                    continue
                child_idx = cb.data_fint(1)
                copy_no = cb.data_fint(2)
                rot_id = cb.data_fint(3)
                tx, ty, tz = cb.data_float(4), cb.data_float(5), cb.data_float(6)
                only = cb.data_fint(7) != 0
                override: list[float] | None = None
                if cb.nd > 9:
                    np_p = cb.data_fint(8)
                    if np_p > 0 and cb.nd >= 9 + np_p:
                        override = [cb.data_float(9 + k) for k in range(np_p)]
                placements.append(
                    G3Placement(
                        child_vol_idx=child_idx,
                        copy_no=copy_no,
                        rot_id=rot_id,
                        tx_cm=tx,
                        ty_cm=ty,
                        tz_cm=tz,
                        only=only,
                        override_params_cm=override,
                    )
                )
        elif nin < 0 and vb.links and vb.links[0] != 0:
            db = store.bank(vb.links[0])
            if db is not None and db.nd >= 5:
                division = G3Division(
                    iaxis=db.data_fint(0),
                    child_vol_idx=db.data_fint(1),
                    ndiv=db.data_fint(2),
                    c0=db.data_float(3),
                    step=db.data_float(4),
                )

        volumes[vol_idx] = G3Volume(
            vol_idx=vol_idx,
            name=vname,
            ish=ish,
            tmed_id=tmed_id,
            params_cm=params,
            placements=placements,
            division=division,
        )
        by_name[vname] = vol_idx

    return volumes, by_name


def decode_geant3_geometry(stores: dict[int, ZebraStore]) -> G3Geometry:
    """Decode all GEANT3 ``INIT`` stores into a ``G3Geometry`` bundle."""
    for req_key, label in ((2, "JMATE"), (3, "JTMED"), (4, "JVOLUM"), (5, "JROTM")):
        if req_key not in stores:
            raise ValueError(f"ZEBRA FZ archive is missing required GEANT3 structure {label} (key {req_key})")
    materials = parse_jmate(stores[2])
    media = parse_jtmed(stores[3])
    rotations = parse_jrotm(stores[5])
    volumes, vol_idx_by_name = parse_jvolum(stores[4])
    sets = parse_jset(stores[6]) if 6 in stores else {}
    return G3Geometry(
        materials=materials,
        media=media,
        rotations=rotations,
        volumes=volumes,
        vol_idx_by_name=vol_idx_by_name,
        sets=sets,
    )


def _normalize_phi_delta_deg(dphi_deg: float) -> float:
    if dphi_deg <= 0.0:
        dphi_deg += 360.0
    if dphi_deg > 360.0:
        dphi_deg = 360.0
    return dphi_deg


def _gtra_to_arb8_vertices_mm(p: list[float]) -> tuple[float, list[list[float]]]:
    """Convert GEANT3 ``GTRA`` (12 leading params, cm/deg) to exact ``arb8`` (dz_mm, 8 XY corners)."""
    dz = p[0] * CM_TO_MM
    th = p[1] * DEG_TO_RAD
    ph = p[2] * DEG_TO_RAD
    tw = p[3] * DEG_TO_RAD
    h1, bl1, tl1, a1 = p[4] * CM_TO_MM, p[5] * CM_TO_MM, p[6] * CM_TO_MM, p[7] * DEG_TO_RAD
    h2, bl2, tl2, a2 = p[8] * CM_TO_MM, p[9] * CM_TO_MM, p[10] * CM_TO_MM, p[11] * DEG_TO_RAD

    dx_c = dz * math.tan(th) * math.cos(ph)
    dy_c = dz * math.tan(th) * math.sin(ph)

    def _plane(h: float, bl: float, tl: float, alpha: float, angle: float, cx: float, cy: float) -> list[list[float]]:
        ta = math.tan(alpha)
        # Clockwise winding matching ROOT TGeoArb8 / TGeoGtra
        raw = [
            (-h * ta - bl, -h),
            (+h * ta - tl, +h),
            (+h * ta + tl, +h),
            (-h * ta + bl, -h),
        ]
        ca, sa = math.cos(angle), math.sin(angle)
        return [[round(x * ca - y * sa + cx, 6), round(x * sa + y * ca + cy, 6)] for x, y in raw]

    verts = _plane(h1, bl1, tl1, a1, -0.5 * tw, -dx_c, -dy_c) + _plane(
        h2, bl2, tl2, a2, +0.5 * tw, +dx_c, +dy_c
    )
    return dz, verts


def _sanitize_z_planes(
    zs: list[float], rmins: list[float], rmaxs: list[float]
) -> tuple[list[float], list[float], list[float]]:
    """Clean legacy GEANT3 PCON/PGON Z-planes for ROOT TGeo / Geant4 compatibility.

    - Removes consecutive exact duplicate (z, rmin, rmax) sections.
    - Ensures the first two and last two sections do not share identical Z
      (dropping zero-thickness end caps or nudging by 1e-3 mm otherwise).
    """
    planes: list[list[float]] = []
    for z, rmin, rmax in zip(zs, rmins, rmaxs):
        rmin = max(0.0, rmin)
        rmax = max(rmin, rmax)
        if planes:
            pz, pr0, pr1 = planes[-1]
            if abs(z - pz) < 1e-5 and abs(rmin - pr0) < 1e-5 and abs(rmax - pr1) < 1e-5:
                continue
        planes.append([z, rmin, rmax])

    # Drop degenerate zero-thickness duplicate-Z leading/trailing caps
    while len(planes) > 2 and abs(planes[0][0] - planes[1][0]) < 1e-5:
        if abs(planes[0][2] - planes[0][1]) < 1e-5:
            planes.pop(0)
        else:
            planes[0][0] -= 1e-3
            break
    while len(planes) > 2 and abs(planes[-1][0] - planes[-2][0]) < 1e-5:
        if abs(planes[-1][2] - planes[-1][1]) < 1e-5:
            planes.pop()
        else:
            planes[-1][0] += 1e-3
            break

    return (
        [p[0] for p in planes],
        [p[1] for p in planes],
        [p[2] for p in planes],
    )


def lower_geant3_zebra_shape(ish: int, params_cm: list[float]) -> tuple[str, dict[str, Any]]:
    """Lower a GEANT3 ``JVOLUM``/``GSPOSP`` shape (with internal stored params) to canonical LEPacy."""
    p = params_cm
    if ish == 1:  # BOX
        return "box", {"dx": p[0] * CM_TO_MM, "dy": p[1] * CM_TO_MM, "dz": p[2] * CM_TO_MM}

    if ish == 2:  # TRD1
        return "trd", {
            "dx1": p[0] * CM_TO_MM,
            "dx2": p[1] * CM_TO_MM,
            "dy1": p[2] * CM_TO_MM,
            "dy2": p[2] * CM_TO_MM,
            "dz": p[3] * CM_TO_MM,
        }

    if ish == 3:  # TRD2
        return "trd", {
            "dx1": p[0] * CM_TO_MM,
            "dx2": p[1] * CM_TO_MM,
            "dy1": p[2] * CM_TO_MM,
            "dy2": p[3] * CM_TO_MM,
            "dz": p[4] * CM_TO_MM,
        }

    if ish == 4:  # TRAP (JVOLUM stores tx=tan(th)cos(ph), ty=tan(th)sin(ph), tan(a1), tan(a2))
        dz = p[0] * CM_TO_MM
        tx, ty = p[1], p[2]
        theta = math.atan(math.hypot(tx, ty))
        phi = math.atan2(ty, tx) if (tx != 0.0 or ty != 0.0) else 0.0
        return "trap", {
            "dz": dz,
            "theta": theta,
            "phi": phi,
            "h1": p[3] * CM_TO_MM,
            "bl1": p[4] * CM_TO_MM,
            "tl1": p[5] * CM_TO_MM,
            "alpha1": math.atan(p[6]),
            "h2": p[7] * CM_TO_MM,
            "bl2": p[8] * CM_TO_MM,
            "tl2": p[9] * CM_TO_MM,
            "alpha2": math.atan(p[10]),
        }

    if ish == 5:  # TUBE
        return "tube", {
            "rmin": max(0.0, p[0] * CM_TO_MM),
            "rmax": p[1] * CM_TO_MM,
            "dz": p[2] * CM_TO_MM,
            "phi_start": 0.0,
            "phi_delta": 2.0 * math.pi,
        }

    if ish == 6:  # TUBS
        phi1 = p[3]
        dphi = _normalize_phi_delta_deg(p[4] - p[3])
        return "tube", {
            "rmin": max(0.0, p[0] * CM_TO_MM),
            "rmax": p[1] * CM_TO_MM,
            "dz": p[2] * CM_TO_MM,
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
        }

    if ish == 7:  # CONE
        return "cone", {
            "dz": p[0] * CM_TO_MM,
            "rmin1": max(0.0, p[1] * CM_TO_MM),
            "rmax1": p[2] * CM_TO_MM,
            "rmin2": max(0.0, p[3] * CM_TO_MM),
            "rmax2": p[4] * CM_TO_MM,
            "phi_start": 0.0,
            "phi_delta": 2.0 * math.pi,
        }

    if ish == 8:  # CONS
        phi1 = p[5]
        dphi = _normalize_phi_delta_deg(p[6] - p[5])
        return "cone", {
            "dz": p[0] * CM_TO_MM,
            "rmin1": max(0.0, p[1] * CM_TO_MM),
            "rmax1": p[2] * CM_TO_MM,
            "rmin2": max(0.0, p[3] * CM_TO_MM),
            "rmax2": p[4] * CM_TO_MM,
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
        }

    if ish == 9:  # SPHE
        return "sphere", {
            "rmin": max(0.0, p[0] * CM_TO_MM),
            "rmax": p[1] * CM_TO_MM,
            "theta_start": p[2] * DEG_TO_RAD,
            "theta_delta": (p[3] - p[2]) * DEG_TO_RAD,
            "phi_start": p[4] * DEG_TO_RAD,
            "phi_delta": _normalize_phi_delta_deg(p[5] - p[4]) * DEG_TO_RAD,
        }

    if ish == 10:  # PARA -> exact trap (JVOLUM stores dx, dy, dz, tan(alpha), tx, ty)
        dx, dy, dz = p[0] * CM_TO_MM, p[1] * CM_TO_MM, p[2] * CM_TO_MM
        alpha = math.atan(p[3])
        tx, ty = p[4], p[5]
        theta = math.atan(math.hypot(tx, ty))
        phi = math.atan2(ty, tx) if (tx != 0.0 or ty != 0.0) else 0.0
        return "trap", {
            "dz": dz,
            "theta": theta,
            "phi": phi,
            "h1": dy,
            "bl1": dx,
            "tl1": dx,
            "alpha1": alpha,
            "h2": dy,
            "bl2": dx,
            "tl2": dx,
            "alpha2": alpha,
        }

    if ish == 11:  # PGON (phi1, dphi, npdv, nz, [z, rmin, rmax] * nz)
        phi1 = p[0]
        dphi = _normalize_phi_delta_deg(p[1])
        nsides = int(round(p[2]))
        nz = int(round(p[3]))
        zs, rmins, rmaxs = [], [], []
        for k in range(nz):
            zs.append(p[4 + 3 * k] * CM_TO_MM)
            rmins.append(max(0.0, p[5 + 3 * k] * CM_TO_MM))
            rmaxs.append(p[6 + 3 * k] * CM_TO_MM)
        zs, rmins, rmaxs = _sanitize_z_planes(zs, rmins, rmaxs)
        return "polyhedra", {
            "num_sides": max(1, nsides),
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
            "z": zs,
            "rmin": rmins,
            "rmax": rmaxs,
        }

    if ish == 12:  # PCON (phi1, dphi, nz, [z, rmin, rmax] * nz)
        phi1 = p[0]
        dphi = _normalize_phi_delta_deg(p[1])
        nz = int(round(p[2]))
        zs, rmins, rmaxs = [], [], []
        for k in range(nz):
            zs.append(p[3 + 3 * k] * CM_TO_MM)
            rmins.append(max(0.0, p[4 + 3 * k] * CM_TO_MM))
            rmaxs.append(p[5 + 3 * k] * CM_TO_MM)
        zs, rmins, rmaxs = _sanitize_z_planes(zs, rmins, rmaxs)
        return "polycone", {
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
            "z": zs,
            "rmin": rmins,
            "rmax": rmaxs,
        }

    if ish == 13:  # ELTU
        return "eltube", {"dx": p[0] * CM_TO_MM, "dy": p[1] * CM_TO_MM, "dz": p[2] * CM_TO_MM}

    if ish == 14:  # HYPE
        return "hype", {
            "rmin": max(0.0, p[0] * CM_TO_MM),
            "rmax": p[1] * CM_TO_MM,
            "dz": p[2] * CM_TO_MM,
            "stereo_in": p[3] * DEG_TO_RAD,
            "stereo_out": p[3] * DEG_TO_RAD,
        }

    if ish == 28:  # GTRA -> exact 8-vertex arb8
        dz, verts = _gtra_to_arb8_vertices_mm(p)
        return "arb8", {"dz": dz, "vertices": verts}

    if ish == 29:  # CTUB
        phi1 = p[3]
        dphi = _normalize_phi_delta_deg(p[4] - p[3])
        return "cut_tube", {
            "rmin": max(0.0, p[0] * CM_TO_MM),
            "rmax": p[1] * CM_TO_MM,
            "dz": p[2] * CM_TO_MM,
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
            "n_low": [p[5], p[6], p[7]],
            "n_high": [p[8], p[9], p[10]],
        }

    raise ValueError(f"Unsupported GEANT3 shape code {ish} ({G3_SHAPE_NAMES.get(ish, 'UNKNOWN')})")


def expand_division(
    parent_ish: int,
    parent_params_cm: list[float],
    div: G3Division,
) -> tuple[int, list[float], list[tuple[tuple[float, float, float], tuple[float, ...]]]]:
    """Expand a GEANT3 ``GSDVN``/``GSDVT`` division into a canonical child shape + ``ndiv`` transforms.

    Returns ``(child_ish, child_params_cm, [(translation_cm, rot3x3_rowmajor), ...])``.
    For azimuthal (``iaxis == 2`` on TUBE/TUBS/PGON/PCON), the slice is centered
    at local ``phi = 0`` (spanning ``[-step/2, +step/2]``) and rotated by
    ``c0 + (k + 0.5) * step`` around Z, matching GEANT3's divided daughter frame.
    """
    ndiv = div.ndiv
    c0 = div.c0
    step = div.step
    ident = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)

    def _rot_z(deg: float) -> tuple[float, ...]:
        rad = deg * DEG_TO_RAD
        c, s = math.cos(rad), math.sin(rad)
        return (c, -s, 0.0, s, c, 0.0, 0.0, 0.0, 1.0)

    # BOX divided along X (1), Y (2), or Z (3)
    if parent_ish == 1:
        dx, dy, dz = parent_params_cm[0], parent_params_cm[1], parent_params_cm[2]
        if div.iaxis == 1:
            cpar = [0.5 * step, dy, dz]
            xforms = [((c0 + (k + 0.5) * step, 0.0, 0.0), ident) for k in range(ndiv)]
            return 1, cpar, xforms
        if div.iaxis == 2:
            cpar = [dx, 0.5 * step, dz]
            xforms = [((0.0, c0 + (k + 0.5) * step, 0.0), ident) for k in range(ndiv)]
            return 1, cpar, xforms
        if div.iaxis == 3:
            cpar = [dx, dy, 0.5 * step]
            xforms = [((0.0, 0.0, c0 + (k + 0.5) * step), ident) for k in range(ndiv)]
            return 1, cpar, xforms

    # TUBE (5) or TUBS (6)
    if parent_ish in (5, 6):
        rmin, rmax, dz = parent_params_cm[0], parent_params_cm[1], parent_params_cm[2]
        if div.iaxis == 1:  # R division
            # Different radii per slice are unusual in OPAL (0 occurrences); guard cleanly.
            raise ValueError("Radial division of TUBE/TUBS requires per-slice solids")
        if div.iaxis == 2:  # PHI division
            cpar = [rmin, rmax, dz, -0.5 * step, 0.5 * step]
            xforms = [((0.0, 0.0, 0.0), _rot_z(c0 + (k + 0.5) * step)) for k in range(ndiv)]
            return 6, cpar, xforms
        if div.iaxis == 3:  # Z division
            if parent_ish == 5:
                cpar = [rmin, rmax, 0.5 * step]
            else:
                cpar = [rmin, rmax, 0.5 * step, parent_params_cm[3], parent_params_cm[4]]
            xforms = [((0.0, 0.0, c0 + (k + 0.5) * step), ident) for k in range(ndiv)]
            return parent_ish, cpar, xforms

    # PGON (11) divided in PHI (iaxis=2)
    if parent_ish == 11 and div.iaxis == 2:
        parent_dphi = _normalize_phi_delta_deg(parent_params_cm[1])
        parent_nsides = int(round(parent_params_cm[2]))
        child_nsides = max(1, int(round(parent_nsides * step / parent_dphi)))
        cpar = [-0.5 * step, step, float(child_nsides)] + list(parent_params_cm[3:])
        xforms = [((0.0, 0.0, 0.0), _rot_z(c0 + (k + 0.5) * step)) for k in range(ndiv)]
        return 11, cpar, xforms

    # PCON (12) divided in PHI (iaxis=2)
    if parent_ish == 12 and div.iaxis == 2:
        cpar = [-0.5 * step, step] + list(parent_params_cm[2:])
        xforms = [((0.0, 0.0, 0.0), _rot_z(c0 + (k + 0.5) * step)) for k in range(ndiv)]
        return 12, cpar, xforms

    raise ValueError(
        f"Unsupported GEANT3 division: parent_ish={parent_ish} ({G3_SHAPE_NAMES.get(parent_ish)}), "
        f"iaxis={div.iaxis}, ndiv={ndiv}"
    )
