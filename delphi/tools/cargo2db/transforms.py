"""DELPHI DDAPP (ddapp600.car) rigid transforms -> canonical LEPacy Transform3D.

Verified against `ddapp600.car` decks `DXMATR`, `DL4MTX`, `DL4MUL`, `DL4UPP`,
and `DTRANS`, and cross-checked against real DELPHI VDX silicon ladder
placements (`MTRX`, `REFR`, and `USER` survey endpoints).

Convention:
- Canonical `Transform3D` is active local-to-parent in mm:
      x_parent = R @ x_local + t_mm
- DELPHI `MTRX` (12 words, cm):
      t_cm = vals[0:3]
      R    = row-major 3x3 from vals[3:12]
- DELPHI `REFR` (6 words: x, y, z [cm], phi, theta, psi [deg]):
      `DXMATR` builds Fortran column-major `MX33 = Rz(phi) Rx(theta) Rz(psi)`
      and copies it linearly into `RMATR(4..12)`.
      `DL4MTX(MODE=1)` / `DTRANS` then interpret `RMATR(4..12)` row-major,
      yielding `R_local_to_parent = MX33^T = Rz(-psi) Rx(-theta) Rz(-phi)`.
"""

from __future__ import annotations

import math
from typing import Sequence

from lepacy_db.models import Transform3D

CM_TO_MM = 10.0


def _reorthonormalize(
    r: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
    *,
    snap_tol: float = 1e-3,
) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    """Apply modified Gram-Schmidt polar cleanup for single-precision Fortran MTRX floats.

    Only cleans up tiny numerical drift (e.g. 0.9999999 from 7-digit REAL*4);
    genuinely non-orthogonal matrices are left untouched so validation catches them.
    """
    # Compute max |R^T R - I|
    max_err = 0.0
    for i in range(3):
        for j in range(3):
            dot = r[0][i] * r[0][j] + r[1][i] * r[1][j] + r[2][i] * r[2][j]
            err = abs(dot - (1.0 if i == j else 0.0))
            if err > max_err:
                max_err = err
    if max_err == 0.0 or max_err > snap_tol:
        return r

    # Row-wise modified Gram-Schmidt (exact orthogonal projection to first order)
    v0 = list(r[0])
    n0 = math.sqrt(v0[0] * v0[0] + v0[1] * v0[1] + v0[2] * v0[2])
    if n0 == 0.0:
        return r
    u0 = [c / n0 for c in v0]

    v1 = list(r[1])
    d01 = u0[0] * v1[0] + u0[1] * v1[1] + u0[2] * v1[2]
    v1 = [v1[k] - d01 * u0[k] for k in range(3)]
    n1 = math.sqrt(v1[0] * v1[0] + v1[1] * v1[1] + v1[2] * v1[2])
    if n1 == 0.0:
        return r
    u1 = [c / n1 for c in v1]

    # Preserve handedness (det sign) of original matrix
    det = (
        r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1])
        - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
        + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0])
    )
    sign = 1.0 if det >= 0.0 else -1.0
    u2 = [
        sign * (u0[1] * u1[2] - u0[2] * u1[1]),
        sign * (u0[2] * u1[0] - u0[0] * u1[2]),
        sign * (u0[0] * u1[1] - u0[1] * u1[0]),
    ]
    return (
        (u0[0], u0[1], u0[2]),
        (u1[0], u1[1], u1[2]),
        (u2[0], u2[1], u2[2]),
    )


def refr_to_transform3d(vals_cm_deg: Sequence[float]) -> Transform3D:
    """Convert DELPHI REFR (tx, ty, tz [cm], phi, theta, psi [deg]) to Transform3D (mm)."""
    if len(vals_cm_deg) < 6:
        raise ValueError(f"REFR requires 6 numbers, got {len(vals_cm_deg)}")
    tx = float(vals_cm_deg[0]) * CM_TO_MM
    ty = float(vals_cm_deg[1]) * CM_TO_MM
    tz = float(vals_cm_deg[2]) * CM_TO_MM
    phi_deg = float(vals_cm_deg[3])
    theta_deg = float(vals_cm_deg[4])
    psi_deg = float(vals_cm_deg[5])

    if abs(phi_deg) + abs(theta_deg) + abs(psi_deg) <= 1e-9:
        return Transform3D.translation(tx, ty, tz)

    cphi = math.cos(math.radians(phi_deg))
    sphi = math.sin(math.radians(phi_deg))
    cthe = math.cos(math.radians(theta_deg))
    sthe = math.sin(math.radians(theta_deg))
    cpsi = math.cos(math.radians(psi_deg))
    spsi = math.sin(math.radians(psi_deg))

    # Exact DXMATR + DL4MTX(MODE=1) result: R = MX33^T
    r00 = +cpsi * cphi - spsi * cthe * sphi
    r01 = +cpsi * sphi + spsi * cthe * cphi
    r02 = +spsi * sthe

    r10 = -spsi * cphi - cpsi * cthe * sphi
    r11 = -spsi * sphi + cpsi * cthe * cphi
    r12 = +cpsi * sthe

    r20 = +sthe * sphi
    r21 = -sthe * cphi
    r22 = +cthe

    return Transform3D(tx, ty, tz, r00, r01, r02, r10, r11, r12, r20, r21, r22)


def mtrx_to_transform3d(vals_cm: Sequence[float]) -> Transform3D:
    """Convert DELPHI MTRX (12 floats: tx,ty,tz [cm], row-major 3x3 R) to Transform3D (mm)."""
    if len(vals_cm) < 12:
        raise ValueError(f"MTRX requires 12 numbers, got {len(vals_cm)}")
    tx = float(vals_cm[0]) * CM_TO_MM
    ty = float(vals_cm[1]) * CM_TO_MM
    tz = float(vals_cm[2]) * CM_TO_MM
    rot = (
        (float(vals_cm[3]), float(vals_cm[4]), float(vals_cm[5])),
        (float(vals_cm[6]), float(vals_cm[7]), float(vals_cm[8])),
        (float(vals_cm[9]), float(vals_cm[10]), float(vals_cm[11])),
    )
    rot = _reorthonormalize(rot)
    return Transform3D.from_matrix(rot, (tx, ty, tz))


def compose_transforms(parent: Transform3D, child: Transform3D) -> Transform3D:
    """Compose rigid transforms: (parent o child)(x) = parent(child(x))."""
    rp = parent.rotation_matrix()
    rc = child.rotation_matrix()
    r = tuple(
        tuple(rp[i][0] * rc[0][j] + rp[i][1] * rc[1][j] + rp[i][2] * rc[2][j] for j in range(3))
        for i in range(3)
    )
    t = parent.apply((child.tx, child.ty, child.tz))
    return Transform3D.from_matrix(r, t)  # type: ignore[arg-type]


def invert_transform(t: Transform3D) -> Transform3D:
    """Invert a rigid transform: R_inv = R^T, t_inv = -R^T @ t."""
    r = t.rotation_matrix()
    rt = (
        (r[0][0], r[1][0], r[2][0]),
        (r[0][1], r[1][1], r[2][1]),
        (r[0][2], r[1][2], r[2][2]),
    )
    tx = -(rt[0][0] * t.tx + rt[0][1] * t.ty + rt[0][2] * t.tz)
    ty = -(rt[1][0] * t.tx + rt[1][1] * t.ty + rt[1][2] * t.tz)
    tz = -(rt[2][0] * t.tx + rt[2][1] * t.ty + rt[2][2] * t.tz)
    return Transform3D.from_matrix(rt, (tx, ty, tz))


def is_identity_transform(t: Transform3D, *, pos_tol: float = 1e-9, rot_tol: float = 1e-9) -> bool:
    """Return True if transform is identity within tolerances."""
    if abs(t.tx) > pos_tol or abs(t.ty) > pos_tol or abs(t.tz) > pos_tol:
        return False
    return (
        abs(t.r00 - 1.0) <= rot_tol
        and abs(t.r11 - 1.0) <= rot_tol
        and abs(t.r22 - 1.0) <= rot_tol
        and abs(t.r01) <= rot_tol
        and abs(t.r02) <= rot_tol
        and abs(t.r10) <= rot_tol
        and abs(t.r12) <= rot_tol
        and abs(t.r20) <= rot_tol
        and abs(t.r21) <= rot_tol
    )
