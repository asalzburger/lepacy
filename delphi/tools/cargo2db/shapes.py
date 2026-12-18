"""DELPHI DDAPP (ddapp600.car) shape & COMG boolean lowering -> canonical LEPacy solids.

All 13 DELPHI primitives (`BRIK`, `CYL1`, `CYL2`, `CYL3`, `FORB`, `POL4`, `POL6`,
`PL03`, `PL04`, `PL34`, `PL44`, `PARA`, `SPHE`), `DUMY` (assembly), and `COMG`
boolean algebra (`+`, `-`, `*`, `:`, parentheses) are lowered strictly to
canonical `lepacy_db` solids in **mm** and **rad**, verified against
`ddapp600.car`.

Design invariant:
- Every primitive solid preserves the exact DELPHI local origin `(0, 0, 0)`.
  In particular, off-center `CYL1`/`CYL3` (`zmin + zmax != 0`) lower to exact
  2-plane `polycone` solids rather than shifted `tube`/`cone` solids, so child
  frames and `COMG` operand frames never suffer origin-offset mismatches.
- A `COMG` expression whose root operand carries a non-identity `:ref`
  transform returns `(solid_name, frame_offset)` so the caller composes
  `frame_offset` into the volume's placement and `invert(frame_offset)` into
  direct children's placements — exact for every DELPHI expression without
  introducing synthetic dummy booleans.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Sequence

from lepacy_db.models import BooleanOp, Solid, Transform3D

from .transforms import CM_TO_MM, compose_transforms, invert_transform, is_identity_transform

EPS = 1e-6


# ---------------------------------------------------------------------------
# 3D mesh / orientation helpers for tessellated solids
# ---------------------------------------------------------------------------

def _cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _signed_mesh_volume(
    verts: list[list[float]],
    facets: list[list[int]],
) -> float:
    """Compute 6 * signed volume of a closed triangle/quad mesh."""
    vol6 = 0.0
    for f in facets:
        v0 = (verts[f[0]][0], verts[f[0]][1], verts[f[0]][2])
        for i in range(1, len(f) - 1):
            v1 = (verts[f[i]][0], verts[f[i]][1], verts[f[i]][2])
            v2 = (verts[f[i + 1]][0], verts[f[i + 1]][1], verts[f[i + 1]][2])
            vol6 += _dot(v0, _cross(v1, v2))
    return vol6 / 6.0


def _ensure_outward_winding(
    verts: list[list[float]],
    facets: list[list[int]],
) -> list[list[int]]:
    """Flip all facet orientations if signed volume is negative."""
    if _signed_mesh_volume(verts, facets) < 0.0:
        return [list(reversed(f)) for f in facets]
    return facets


def _non_degenerate_tri(
    verts: list[list[float]],
    i0: int,
    i1: int,
    i2: int,
    area_tol: float = 1e-10,
) -> bool:
    if i0 == i1 or i1 == i2 or i0 == i2:
        return False
    p0 = (verts[i0][0], verts[i0][1], verts[i0][2])
    p1 = (verts[i1][0], verts[i1][1], verts[i1][2])
    p2 = (verts[i2][0], verts[i2][1], verts[i2][2])
    c = _cross(_sub(p1, p0), _sub(p2, p0))
    return _dot(c, c) > area_tol


def _add_quad_as_tris(
    verts: list[list[float]],
    facets: list[list[int]],
    i0: int,
    i1: int,
    i2: int,
    i3: int,
) -> None:
    if _non_degenerate_tri(verts, i0, i1, i2):
        facets.append([i0, i1, i2])
    if _non_degenerate_tri(verts, i0, i2, i3):
        facets.append([i0, i2, i3])


def _normalize_phi_deg(phi1: float, phi2: float) -> tuple[float, float]:
    """Return `(phi_start_rad, phi_delta_rad)` with `0 < phi_delta <= 2*pi`."""
    dphi = phi2 - phi1
    if dphi < 0.0:
        dphi += 360.0
    if dphi <= EPS or abs(dphi - 360.0) <= 1e-4 or dphi > 360.0:
        dphi = 360.0
    return math.radians(phi1), math.radians(dphi)


def _rz_polygon_z_planes(
    r1: float,
    r2: float,
    zl1: float,
    zu1: float,
    zl2: float,
    zu2: float,
) -> tuple[list[float], list[float], list[float]]:
    """Compute exact sorted `(z, rmin, rmax)` planes for a trapezoid in `(r, z)`."""
    if r1 > r2:
        r1, r2 = r2, r1
        zl1, zl2 = zl2, zl1
        zu1, zu2 = zu2, zu1
    if zl1 > zu1:
        zl1, zu1 = zu1, zl1
    if zl2 > zu2:
        zl2, zu2 = zu2, zl2

    # 4 edges of the trapezoid polygon in (r, z)
    poly = [(r1, zl1), (r2, zl2), (r2, zu2), (r1, zu1)]
    edges = [(poly[i], poly[(i + 1) % 4]) for i in range(4)]

    raw_zs = sorted({zl1, zu1, zl2, zu2})
    zs: list[float] = []
    for zv in raw_zs:
        if not zs or abs(zv - zs[-1]) > 1e-5:
            zs.append(zv)
    if len(zs) < 2:
        # Degenerate zero-height slice guard
        zs = [zs[0] - 0.001, zs[0] + 0.001]

    rmins: list[float] = []
    rmaxs: list[float] = []
    for zv in zs:
        rs: list[float] = []
        for (ra, za), (rb, zb) in edges:
            if abs(za - zb) <= 1e-9:
                if abs(zv - za) <= 1e-5:
                    rs.extend([ra, rb])
            else:
                zlo, zhi = (za, zb) if za < zb else (zb, za)
                if zlo - 1e-5 <= zv <= zhi + 1e-5:
                    t = max(0.0, min(1.0, (zv - za) / (zb - za)))
                    rs.append(ra + t * (rb - ra))
        if not rs:
            rs = [r1, r2]
        r_lo = max(0.0, min(rs))
        r_hi = max(r_lo, max(rs))
        rmins.append(r_lo)
        rmaxs.append(r_hi)
    return zs, rmins, rmaxs


# ---------------------------------------------------------------------------
# Individual DELPHI primitive lowerers (cm/deg -> mm/rad)
# ---------------------------------------------------------------------------

def _lower_brik(name: str, p: Sequence[float]) -> Solid:
    dx = abs(float(p[0])) * 5.0
    dy = abs(float(p[1])) * 5.0
    dz = abs(float(p[2])) * 5.0
    return Solid(
        name=name,
        shape_type="box",
        params={"dx": dx, "dy": dy, "dz": dz},
        source_shape="BRIK",
    )


def _lower_cyl1(name: str, p: Sequence[float]) -> Solid:
    phi_start, phi_delta = _normalize_phi_deg(float(p[0]), float(p[1]))
    rmin = max(0.0, float(p[2])) * CM_TO_MM
    rmax = max(0.0, float(p[3])) * CM_TO_MM
    if rmin > rmax:
        rmin, rmax = rmax, rmin
    zmin = float(p[4]) * CM_TO_MM
    zmax = float(p[5]) * CM_TO_MM
    if zmin > zmax:
        zmin, zmax = zmax, zmin

    if abs(zmin + zmax) <= 1e-4:
        return Solid(
            name=name,
            shape_type="tube",
            params={
                "rmin": rmin,
                "rmax": rmax,
                "dz": 0.5 * (zmax - zmin),
                "phi_start": phi_start,
                "phi_delta": phi_delta,
            },
            source_shape="CYL1",
        )
    return Solid(
        name=name,
        shape_type="polycone",
        params={
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "z": [zmin, zmax],
            "rmin": [rmin, rmin],
            "rmax": [rmax, rmax],
        },
        source_shape="CYL1",
    )


def _lower_cyl2(name: str, p: Sequence[float]) -> Solid:
    phi_start, phi_delta = _normalize_phi_deg(float(p[0]), float(p[1]))
    r1 = max(0.0, float(p[2])) * CM_TO_MM
    r2 = max(0.0, float(p[3])) * CM_TO_MM
    zl1 = float(p[4]) * CM_TO_MM
    zu1 = float(p[5]) * CM_TO_MM
    zl2 = float(p[6]) * CM_TO_MM
    zu2 = float(p[7]) * CM_TO_MM
    zs, rmins, rmaxs = _rz_polygon_z_planes(r1, r2, zl1, zu1, zl2, zu2)
    return Solid(
        name=name,
        shape_type="polycone",
        params={
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "z": zs,
            "rmin": rmins,
            "rmax": rmaxs,
        },
        source_shape="CYL2",
    )


def _lower_cyl3(name: str, p: Sequence[float]) -> Solid:
    phi_start, phi_delta = _normalize_phi_deg(float(p[0]), float(p[1]))
    zmin = float(p[2]) * CM_TO_MM
    zmax = float(p[3]) * CM_TO_MM
    rmin1 = max(0.0, float(p[4])) * CM_TO_MM
    rmax1 = max(0.0, float(p[5])) * CM_TO_MM
    rmin2 = max(0.0, float(p[6])) * CM_TO_MM
    rmax2 = max(0.0, float(p[7])) * CM_TO_MM
    if rmin1 > rmax1:
        rmin1, rmax1 = rmax1, rmin1
    if rmin2 > rmax2:
        rmin2, rmax2 = rmax2, rmin2
    if zmin > zmax:
        zmin, zmax = zmax, zmin
        rmin1, rmin2 = rmin2, rmin1
        rmax1, rmax2 = rmax2, rmax1

    if abs(zmin + zmax) <= 1e-4:
        return Solid(
            name=name,
            shape_type="cone",
            params={
                "dz": 0.5 * (zmax - zmin),
                "rmin1": rmin1,
                "rmax1": rmax1,
                "rmin2": rmin2,
                "rmax2": rmax2,
                "phi_start": phi_start,
                "phi_delta": phi_delta,
            },
            source_shape="CYL3",
        )
    return Solid(
        name=name,
        shape_type="polycone",
        params={
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "z": [zmin, zmax],
            "rmin": [rmin1, rmin2],
            "rmax": [rmax1, rmax2],
        },
        source_shape="CYL3",
    )


def _lower_forb(name: str, p: Sequence[float]) -> Solid:
    """Exact DLFORB (ddapp600.car L14385-14447) 8-vertex hexahedron -> tessellated."""
    alpha = math.radians(float(p[0]))
    beta = math.radians(float(p[1]))
    r1 = float(p[2]) * CM_TO_MM
    r2 = float(p[3]) * CM_TO_MM
    width = float(p[4]) * CM_TO_MM
    zumin = float(p[5]) * CM_TO_MM
    zumax = float(p[6]) * CM_TO_MM
    zlmin = float(p[7]) * CM_TO_MM
    zlmax = float(p[8]) * CM_TO_MM

    ca, sa = math.cos(alpha), math.sin(alpha)
    dx = 0.5 * width * math.cos(beta - alpha)
    dy = 0.5 * width * math.sin(beta - alpha)

    # Exact DLFORB 1-based vertices mapped to 0-based indices 0..7
    # 0:(R2,-,ZUMAX), 1:(R2,+,ZUMAX), 2:(R2,-,ZUMIN), 3:(R2,+,ZUMIN),
    # 4:(R1,-,ZLMAX), 5:(R1,+,ZLMAX), 6:(R1,-,ZLMIN), 7:(R1,+,ZLMIN)
    verts = [
        [r2 * ca - dx, r2 * sa + dy, zumax],  # 0 (Fortran 1)
        [r2 * ca + dx, r2 * sa - dy, zumax],  # 1 (Fortran 2)
        [r2 * ca - dx, r2 * sa + dy, zumin],  # 2 (Fortran 3)
        [r2 * ca + dx, r2 * sa - dy, zumin],  # 3 (Fortran 4)
        [r1 * ca - dx, r1 * sa + dy, zlmax],  # 4 (Fortran 5)
        [r1 * ca + dx, r1 * sa - dy, zlmax],  # 5 (Fortran 6)
        [r1 * ca - dx, r1 * sa + dy, zlmin],  # 6 (Fortran 7)
        [r1 * ca + dx, r1 * sa - dy, zlmin],  # 7 (Fortran 8)
    ]
    # 6 quad faces with consistent outward winding (verified by signed volume below)
    quads = [
        (0, 1, 5, 4),  # max-Z face
        (2, 6, 7, 3),  # min-Z face
        (0, 2, 3, 1),  # R2 (top) face
        (4, 5, 7, 6),  # R1 (bottom) face
        (0, 4, 6, 2),  # left side
        (1, 3, 7, 5),  # right side
    ]
    facets: list[list[int]] = []
    for q in quads:
        _add_quad_as_tris(verts, facets, *q)
    facets = _ensure_outward_winding(verts, facets)
    return Solid(
        name=name,
        shape_type="tessellated",
        params={"vertices": verts, "facets": facets},
        source_shape="FORB",
    )


def _lower_plnm(name: str, code: str, p: Sequence[float]) -> Solid:
    """Exact DLPLNM (ddapp600.car L14451-14566) prism/frustum -> tessellated."""
    n = int(code[2])
    m = int(code[3])
    if n == 0:
        n, m = m, 0
    inc = n + max(0, m - 2)
    n_verts = 2 * inc
    if len(p) < 3 * n_verts:
        raise ValueError(f"{code} expects {3 * n_verts} coordinates, got {len(p)}")

    verts = [
        [float(p[3 * i]) * CM_TO_MM, float(p[3 * i + 1]) * CM_TO_MM, float(p[3 * i + 2]) * CM_TO_MM]
        for i in range(n_verts)
    ]

    facets: list[list[int]] = []
    # Side quads around the outer loop 0 .. inc-1 connecting bottom i to top inc+i
    for i in range(inc):
        j = (i + 1) % inc
        _add_quad_as_tris(verts, facets, i, j, inc + j, inc + i)

    # Bottom cap (0..inc-1) and Top cap (inc..2*inc-1) split using DLPLNM's exact
    # cavern decomposition (cavern 1: 0..n-1; cavern 2 if m>2: n-1..inc-1, 0).
    # Triangulate each convex cavern by fan from its first vertex.
    for i in range(1, n - 1):
        if _non_degenerate_tri(verts, 0, i + 1, i):
            facets.append([0, i + 1, i])
        if _non_degenerate_tri(verts, inc, inc + i, inc + i + 1):
            facets.append([inc, inc + i, inc + i + 1])

    if m > 2:
        cav2 = list(range(n - 1, inc)) + [0]
        c0 = cav2[0]
        for k in range(1, len(cav2) - 1):
            c1, c2 = cav2[k], cav2[k + 1]
            if _non_degenerate_tri(verts, c0, c2, c1):
                facets.append([c0, c2, c1])
            if _non_degenerate_tri(verts, inc + c0, inc + c1, inc + c2):
                facets.append([inc + c0, inc + c1, inc + c2])

    facets = _ensure_outward_winding(verts, facets)
    return Solid(
        name=name,
        shape_type="tessellated",
        params={"vertices": verts, "facets": facets},
        source_shape=code,
    )


def _lower_pol4(name: str, p: Sequence[float]) -> Solid:
    """Exact DLPOL6 (POL4 branch, ddapp600.car L14568-14681) -> canonical polyhedra."""
    nunits = max(1, int(round(float(p[0]))))
    ang0_deg = float(p[1])
    cov_deg = float(p[2])
    r1 = max(0.0, float(p[3])) * CM_TO_MM
    r2 = max(0.0, float(p[4])) * CM_TO_MM
    zl1 = float(p[5]) * CM_TO_MM
    zu1 = float(p[6]) * CM_TO_MM
    zl2 = float(p[7]) * CM_TO_MM
    zu2 = float(p[8]) * CM_TO_MM

    phi_start = math.radians(ang0_deg - 0.5 * cov_deg)
    phi_delta = math.radians(min(360.0, nunits * cov_deg))
    zs, rmins, rmaxs = _rz_polygon_z_planes(r1, r2, zl1, zu1, zl2, zu2)

    return Solid(
        name=name,
        shape_type="polyhedra",
        params={
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "num_sides": nunits,
            "z": zs,
            "rmin": rmins,
            "rmax": rmaxs,
        },
        source_shape="POL4",
    )


def _lower_pol6(name: str, p: Sequence[float]) -> Solid:
    """Exact DLPOL6 (POL6 branch, ddapp600.car L14568-14681) -> tessellated (or polyhedra if degenerate)."""
    nunits = max(1, int(round(float(p[0]))))
    ang0_deg = float(p[1])
    cov_deg = float(p[2])
    r1 = max(0.0, float(p[3])) * CM_TO_MM
    rmid = max(0.0, float(p[4])) * CM_TO_MM
    zl1 = float(p[5]) * CM_TO_MM
    zu1 = float(p[6]) * CM_TO_MM
    zlm = float(p[7]) * CM_TO_MM
    zum = float(p[8]) * CM_TO_MM
    r2 = max(0.0, float(p[9])) * CM_TO_MM
    wup = max(0.0, float(p[10])) * CM_TO_MM
    zl2 = float(p[11]) * CM_TO_MM
    zu2 = float(p[12]) * CM_TO_MM

    # Per DLPOL6 L14585: if r2 <= rmid, POL6 reduces to POL4
    if r2 - rmid <= 1e-3:
        sol = _lower_pol4(name, [nunits, ang0_deg, cov_deg, p[3], p[4], p[5], p[6], p[7], p[8]])
        sol.source_shape = "POL6"
        return sol

    half_tan = math.tan(math.radians(0.5 * cov_deg))
    w1_half = r1 * half_tan
    wm_half = rmid * half_tan
    w2_half = 0.5 * wup

    verts: list[list[float]] = []
    facets: list[list[int]] = []

    for k in range(nunits):
        ang = math.radians(ang0_deg + k * cov_deg)
        ca, sa = math.cos(ang), math.sin(ang)

        def to_xyz(u: float, v: float, z: float) -> list[float]:
            return [u * ca - v * sa, u * sa + v * ca, z]

        base = len(verts)
        # 6 bottom vertices (0..5) then 6 top vertices (6..11), CCW in (u, v)
        uv_ring = [
            (r1, -w1_half, zl1, zu1),
            (rmid, -wm_half, zlm, zum),
            (r2, -w2_half, zl2, zu2),
            (r2, +w2_half, zl2, zu2),
            (rmid, +wm_half, zlm, zum),
            (r1, +w1_half, zl1, zu1),
        ]
        unit_verts: list[list[float]] = []
        for u, v, zb, _ in uv_ring:
            unit_verts.append(to_xyz(u, v, zb))
        for u, v, _, zt in uv_ring:
            unit_verts.append(to_xyz(u, v, zt))

        unit_facets: list[list[int]] = []
        # 6 side quads
        for i in range(6):
            j = (i + 1) % 6
            _add_quad_as_tris(unit_verts, unit_facets, i, j, 6 + j, 6 + i)
        # Bottom cap split along rmid ridge (1-4): quads (0,5,4,1) and (1,4,3,2)
        _add_quad_as_tris(unit_verts, unit_facets, 0, 5, 4, 1)
        _add_quad_as_tris(unit_verts, unit_facets, 1, 4, 3, 2)
        # Top cap split along rmid ridge (7-10): quads (6,7,10,11) and (7,8,9,10)
        _add_quad_as_tris(unit_verts, unit_facets, 6, 7, 10, 11)
        _add_quad_as_tris(unit_verts, unit_facets, 7, 8, 9, 10)

        unit_facets = _ensure_outward_winding(unit_verts, unit_facets)
        verts.extend(unit_verts)
        for f in unit_facets:
            facets.append([base + idx for idx in f])

    return Solid(
        name=name,
        shape_type="tessellated",
        params={"vertices": verts, "facets": facets},
        source_shape="POL6",
    )


def _dl4mta(xyz: tuple[float, float, float], a7_deg: float, a8_deg: float) -> list[list[float]]:
    """Exact DL4MTA (ddapp600.car L18670-18709) canonical frame transform."""
    a7 = math.radians(a7_deg)
    a8 = math.radians(a8_deg)
    dw = [
        [+math.sin(a8), -math.sin(a7) * math.cos(a8), -math.cos(a7) * math.cos(a8), 0.0],
        [+math.cos(a8), +math.sin(a7) * math.sin(a8), +math.cos(a7) * math.sin(a8), 0.0],
        [0.0, -math.cos(a7), +math.sin(a7), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]
    for i in range(3):
        dw[i][3] = -(dw[i][0] * xyz[0] + dw[i][1] * xyz[1] + dw[i][2] * xyz[2])
    return dw


def _ray_intersect_quadric(
    dw: list[list[float]],
    r_mm: float,
    d_vec: tuple[float, float, float],
    *,
    is_para: bool,
) -> tuple[float, float, float]:
    """Intersect ray `p(t) = t * d_vec` (t > 0) with D00PAR or D00SPH surface."""
    q0 = (dw[0][3], dw[1][3], dw[2][3])
    qd = (
        dw[0][0] * d_vec[0] + dw[0][1] * d_vec[1] + dw[0][2] * d_vec[2],
        dw[1][0] * d_vec[0] + dw[1][1] * d_vec[1] + dw[1][2] * d_vec[2],
        dw[2][0] * d_vec[0] + dw[2][1] * d_vec[1] + dw[2][2] * d_vec[2],
    )
    if is_para:
        # D00PAR: X'^2 + Z'^2 + 4*R*Y' - 4*R^2 = 0
        a = qd[0] * qd[0] + qd[2] * qd[2]
        b = 2.0 * (q0[0] * qd[0] + q0[2] * qd[2]) + 4.0 * r_mm * qd[1]
        c = q0[0] * q0[0] + q0[2] * q0[2] + 4.0 * r_mm * q0[1] - 4.0 * r_mm * r_mm
    else:
        # D00SPH: X'^2 + Y'^2 + Z'^2 - R^2 = 0
        a = qd[0] * qd[0] + qd[1] * qd[1] + qd[2] * qd[2]
        b = 2.0 * (q0[0] * qd[0] + q0[1] * qd[1] + q0[2] * qd[2])
        c = q0[0] * q0[0] + q0[1] * q0[1] + q0[2] * q0[2] - r_mm * r_mm

    if abs(a) <= 1e-12:
        t = -c / b if abs(b) > 1e-12 else 0.0
    else:
        disc = max(0.0, b * b - 4.0 * a * c)
        sd = math.sqrt(disc)
        t1 = (-b - sd) / (2.0 * a)
        t2 = (-b + sd) / (2.0 * a)
        pos = [tv for tv in (t1, t2) if tv > 0.0]
        if not pos:
            t = max(t1, t2)
        else:
            # Per DLSPHE L14794: for SPHE take the larger positive radius root;
            # for PARA there is one positive root along the mirror ray.
            t = max(pos)
    return (t * d_vec[0], t * d_vec[1], t * d_vec[2])


def _tessellate_para_or_sphe(
    name: str,
    code: str,
    p: Sequence[float],
    *,
    is_para: bool,
    n_theta: int = 6,
    n_phi: int = 6,
) -> Solid:
    """Exact DLSPHE + D00PAR/D00SPH (ddapp600.car L14684-14852) ray-grid shell."""
    rmin = min(float(p[0]), float(p[1])) * CM_TO_MM
    rmax = max(float(p[0]), float(p[1])) * CM_TO_MM
    center = (float(p[2]) * CM_TO_MM, float(p[3]) * CM_TO_MM, float(p[4]) * CM_TO_MM)
    th1_deg = min(float(p[7]), float(p[8]))
    th2_deg = max(float(p[7]), float(p[8]))
    ph1_deg = min(float(p[9]), float(p[10]))
    ph2_deg = max(float(p[9]), float(p[10]))

    # Canonical centered SPHE reduces directly to `sphere`
    if (
        not is_para
        and abs(center[0]) <= 1e-6
        and abs(center[1]) <= 1e-6
        and abs(center[2]) <= 1e-6
    ):
        phi_start, phi_delta = _normalize_phi_deg(ph1_deg, ph2_deg)
        return Solid(
            name=name,
            shape_type="sphere",
            params={
                "rmin": max(0.0, rmin),
                "rmax": rmax,
                "theta_start": math.radians(th1_deg),
                "theta_delta": math.radians(max(EPS, th2_deg - th1_deg)),
                "phi_start": phi_start,
                "phi_delta": phi_delta,
            },
            source_shape="SPHE",
        )

    a7_deg = float(p[5]) if is_para else th1_deg
    a8_deg = float(p[6]) if is_para else ph1_deg
    a8_rad = math.radians(a8_deg)
    dw = _dl4mta(center, a7_deg, a8_deg)

    nt = n_theta + 1
    np_ = n_phi + 1
    verts: list[list[float]] = []

    def grid_idx(layer: int, it: int, ip: int) -> int:
        return layer * (nt * np_) + it * np_ + ip

    for r_shell in (rmin, rmax):
        for it in range(nt):
            th = math.radians(th1_deg + (th2_deg - th1_deg) * it / n_theta)
            sth, cth = math.sin(th), math.cos(th)
            for ip in range(np_):
                ph = math.radians(ph1_deg + (ph2_deg - ph1_deg) * ip / n_phi)
                dx = sth * math.cos(ph)
                dy = sth * math.sin(ph)
                dz = cth * math.cos(ph - a8_rad) if is_para else cth
                pt = _ray_intersect_quadric(dw, r_shell, (dx, dy, dz), is_para=is_para)
                verts.append([pt[0], pt[1], pt[2]])

    facets: list[list[int]] = []
    # Inner (layer 0) and outer (layer 1) surfaces
    for it in range(n_theta):
        for ip in range(n_phi):
            # Inner shell (opposite winding to outer)
            _add_quad_as_tris(
                verts,
                facets,
                grid_idx(0, it, ip),
                grid_idx(0, it + 1, ip),
                grid_idx(0, it + 1, ip + 1),
                grid_idx(0, it, ip + 1),
            )
            # Outer shell
            _add_quad_as_tris(
                verts,
                facets,
                grid_idx(1, it, ip),
                grid_idx(1, it, ip + 1),
                grid_idx(1, it + 1, ip + 1),
                grid_idx(1, it + 1, ip),
            )

    # 4 rim walls connecting inner (0) and outer (1)
    for ip in range(n_phi):
        # it = 0 edge
        _add_quad_as_tris(
            verts,
            facets,
            grid_idx(0, 0, ip),
            grid_idx(0, 0, ip + 1),
            grid_idx(1, 0, ip + 1),
            grid_idx(1, 0, ip),
        )
        # it = n_theta edge
        _add_quad_as_tris(
            verts,
            facets,
            grid_idx(0, n_theta, ip + 1),
            grid_idx(0, n_theta, ip),
            grid_idx(1, n_theta, ip),
            grid_idx(1, n_theta, ip + 1),
        )

    for it in range(n_theta):
        # ip = 0 edge
        _add_quad_as_tris(
            verts,
            facets,
            grid_idx(0, it + 1, 0),
            grid_idx(0, it, 0),
            grid_idx(1, it, 0),
            grid_idx(1, it + 1, 0),
        )
        # ip = n_phi edge
        _add_quad_as_tris(
            verts,
            facets,
            grid_idx(0, it, n_phi),
            grid_idx(0, it + 1, n_phi),
            grid_idx(1, it + 1, n_phi),
            grid_idx(1, it, n_phi),
        )

    facets = _ensure_outward_winding(verts, facets)
    return Solid(
        name=name,
        shape_type="tessellated",
        params={"vertices": verts, "facets": facets},
        source_shape=code,
    )


def lower_primitive_shape(name: str, tokens: Sequence[str]) -> Solid:
    """Lower a single DELPHI `SHAP`/`SHAn` token list `[SHAPE_CODE, p1, p2, ...]` to a canonical `Solid`."""
    if not tokens:
        raise ValueError(f"Empty shape token list for '{name}'")
    code = tokens[0].strip().upper()
    if code == "DUMY":
        return Solid(name=name, shape_type="assembly", params={}, source_shape="DUMY")

    nums = [float(t.replace("D", "E").replace("d", "e")) for t in tokens[1:] if t.strip() != ""]
    if code == "BRIK":
        return _lower_brik(name, nums)
    if code == "CYL1":
        return _lower_cyl1(name, nums)
    if code == "CYL2":
        return _lower_cyl2(name, nums)
    if code == "CYL3":
        return _lower_cyl3(name, nums)
    if code == "FORB":
        return _lower_forb(name, nums)
    if code == "POL4":
        return _lower_pol4(name, nums)
    if code == "POL6":
        return _lower_pol6(name, nums)
    if code in ("PL03", "PL04", "PL34", "PL44"):
        return _lower_plnm(name, code, nums)
    if code == "PARA":
        return _tessellate_para_or_sphe(name, "PARA", nums, is_para=True)
    if code == "SPHE":
        return _tessellate_para_or_sphe(name, "SPHE", nums, is_para=False)
    raise ValueError(f"Unsupported DELPHI shape '{code}' for solid '{name}'")


# ---------------------------------------------------------------------------
# COMG boolean expression parser & emitter (exact DSYNTA grammar)
# ---------------------------------------------------------------------------

@dataclass
class ComgNode:
    kind: str  # 'shape' | 'ref' | 'binop'
    value: str | int = ""
    left: "ComgNode | None" = None
    right: "ComgNode | None" = None


def _tokenize_comg(expr: str) -> list[str]:
    """Tokenize a DELPHI COMG string, ignoring whitespace and Hollerith '_' padding."""
    tokens: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        ch = expr[i]
        if ch in " \t\r\n_":
            i += 1
        elif ch in "+-*:()":
            tokens.append(ch)
            i += 1
        elif ch.isdigit():
            j = i
            while j < n and expr[j].isdigit():
                j += 1
            tokens.append(expr[i:j])
            i = j
        else:
            # Skip any extraneous punctuation (e.g. trailing Hollerith filler)
            i += 1
    return tokens


def parse_comg_expression(expr: str) -> ComgNode:
    """Parse a DELPHI `COMG` expression matching `ddapp600.car` `DSYNTA` precedence.

    Grammar (lowest to highest precedence):
        expr   := term (('+' | '-') term)*
        term   := factor ('*' factor)*
        factor := atom (':' INT)*
        atom   := INT | '(' expr ')'
    """
    toks = _tokenize_comg(expr)
    if not toks:
        raise ValueError(f"Empty COMG expression: {expr!r}")
    pos = 0

    def peek() -> str | None:
        return toks[pos] if pos < len(toks) else None

    def consume(expected: str | None = None) -> str:
        nonlocal pos
        if pos >= len(toks):
            raise ValueError(f"Unexpected end of COMG expression {expr!r}")
        tok = toks[pos]
        if expected is not None and tok != expected:
            raise ValueError(f"Expected {expected!r} in COMG {expr!r}, got {tok!r}")
        pos += 1
        return tok

    def parse_expr() -> ComgNode:
        node = parse_term()
        while peek() in ("+", "-"):
            op = consume()
            rhs = parse_term()
            node = ComgNode(kind="binop", value=op, left=node, right=rhs)
        return node

    def parse_term() -> ComgNode:
        node = parse_factor()
        while peek() == "*":
            op = consume()
            rhs = parse_factor()
            node = ComgNode(kind="binop", value=op, left=node, right=rhs)
        return node

    def parse_factor() -> ComgNode:
        node = parse_atom()
        while peek() == ":":
            consume(":")
            ref_tok = consume()
            if not ref_tok.isdigit():
                raise ValueError(f"Expected integer ref index after ':' in COMG {expr!r}, got {ref_tok!r}")
            node = ComgNode(kind="ref", value=int(ref_tok), left=node)
        return node

    def parse_atom() -> ComgNode:
        tok = peek()
        if tok == "(":
            consume("(")
            node = parse_expr()
            consume(")")
            return node
        if tok is not None and tok.isdigit():
            consume()
            return ComgNode(kind="shape", value=int(tok))
        raise ValueError(f"Unexpected token {tok!r} in COMG expression {expr!r}")

    root = parse_expr()
    if pos != len(toks):
        raise ValueError(f"Trailing tokens {toks[pos:]} in COMG expression {expr!r}")
    return root


_OP_MAP = {"+": "union", "-": "subtraction", "*": "intersection"}


@dataclass
class ComgBuildResult:
    """Result of lowering a COMG boolean tree into canonical solids & boolean_ops."""

    root_solid_name: str
    frame_offset: Transform3D
    solids: list[Solid]
    boolean_ops: list[BooleanOp]


def build_comg_solids(
    base_name: str,
    expr: str,
    shape_map: dict[int, Sequence[str]],
    ref_map: dict[int, Transform3D],
) -> ComgBuildResult:
    """Lower a DELPHI `COMG` expression into canonical `Solid` + `BooleanOp` records.

    Parameters
    ----------
    base_name:
        Canonical base solid name for this volume.
    expr:
        DELPHI `COMG` string (e.g. `'1:1 + 2:2'`, `'4 (1+2):1+(1+2):2'` already
        stripped of its leading word count).
    shape_map:
        Mapping `0 -> SHAP tokens`, `k -> SHAk tokens`.
    ref_map:
        Mapping `r -> REF{r} Transform3D` (in mm).
    """
    ast = parse_comg_expression(expr)
    solids: list[Solid] = []
    boolean_ops: list[BooleanOp] = []
    emitted_leaf_names: dict[int, str] = {}
    op_counter = 0

    def get_leaf(idx: int) -> str:
        if idx in emitted_leaf_names:
            return emitted_leaf_names[idx]
        if idx not in shape_map:
            raise KeyError(f"COMG '{expr}' for '{base_name}' references missing shape index {idx}")
        sname = f"{base_name}__s{idx}"
        sol = lower_primitive_shape(sname, shape_map[idx])
        solids.append(sol)
        emitted_leaf_names[idx] = sname
        return sname

    def emit(node: ComgNode, is_root: bool = False) -> tuple[str, Transform3D]:
        nonlocal op_counter
        if node.kind == "shape":
            assert isinstance(node.value, int)
            return get_leaf(node.value), Transform3D.identity()

        if node.kind == "ref":
            assert node.left is not None and isinstance(node.value, int)
            child_solid, child_t = emit(node.left, is_root=False)
            ref_t = ref_map.get(node.value, Transform3D.identity())
            return child_solid, compose_transforms(ref_t, child_t)

        if node.kind == "binop":
            assert node.left is not None and node.right is not None and isinstance(node.value, str)
            left_solid, left_t = emit(node.left, is_root=False)
            right_solid, right_t = emit(node.right, is_root=False)
            op_counter += 1
            bname = base_name if is_root else f"{base_name}__b{op_counter}"
            rel_t = (
                right_t
                if is_identity_transform(left_t)
                else compose_transforms(invert_transform(left_t), right_t)
            )
            solids.append(
                Solid(
                    name=bname,
                    shape_type="boolean",
                    params={},
                    source_shape="COMG",
                    source={"comg": expr} if is_root else None,
                )
            )
            boolean_ops.append(
                BooleanOp(
                    solid_name=bname,
                    op=_OP_MAP[node.value],
                    left_solid_name=left_solid,
                    right_solid_name=right_solid,
                    transform=rel_t,
                )
            )
            return bname, left_t

        raise ValueError(f"Unknown COMG AST node kind: {node.kind!r}")

    root_name, frame_offset = emit(ast, is_root=True)
    return ComgBuildResult(
        root_solid_name=root_name,
        frame_offset=frame_offset,
        solids=solids,
        boolean_ops=boolean_ops,
    )
