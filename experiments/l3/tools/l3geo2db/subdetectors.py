"""Overlap-free, deduplicated L3 subdetector builders driven by DBL3/RZ + NIM A.

Every subdetector is placed inside the transparent air root ``L3_HALL`` in
mathematically disjoint radial and axial envelopes, with repeated crystals,
modules, sectors, and octants constructed once as template logical volumes and
placed repeatedly for optimal DD4hep / Geant4 runtime performance.
"""

from __future__ import annotations

import math
from typing import Any

from lepacy_db.database import LepacyDatabase
from lepacy_db.models import (
    Alignment,
    LogicalVolume,
    MagneticField,
    Placement,
    Solid,
    Transform3D,
)

from .dbl3_rz import L3DBL3Params


# ---------------------------------------------------------------------------
# Rigid Transform Helpers (all proper rotations, det(R) = +1.0)
# ---------------------------------------------------------------------------


def _rot_z(phi: float, translation: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> Transform3D:
    c, s = math.cos(phi), math.sin(phi)
    return Transform3D.from_matrix(
        ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)),
        translation=translation,
    )


def _rot_pointing(
    theta: float,
    phi: float,
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Transform3D:
    """Proper rotation mapping local (+x, +y, +z) -> (u_theta, u_phi, u_r)."""
    st, ct = math.sin(theta), math.cos(theta)
    sp, cp = math.sin(phi), math.cos(phi)
    return Transform3D.from_matrix(
        (
            (ct * cp, -sp, st * cp),
            (ct * sp, cp, st * sp),
            (-st, 0.0, ct),
        ),
        translation=translation,
    )


def _rot_radial_sector(
    phi: float,
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Transform3D:
    """Proper rotation mapping local (+x, +y, +z) -> (u_phi, +z_global, u_rho)."""
    sp, cp = math.sin(phi), math.cos(phi)
    return Transform3D.from_matrix(
        (
            (-sp, 0.0, cp),
            (cp, 0.0, sp),
            (0.0, 1.0, 0.0),
        ),
        translation=translation,
    )


def _rot_small_xyz(
    rx: float,
    ry: float,
    rz: float,
    translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Transform3D:
    """Exact orthogonal Rz(rz) * Ry(ry) * Rx(rx) rotation for small alignments."""
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    return Transform3D.from_matrix(
        (
            (cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx),
            (sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx),
            (-sy, cy * sx, cy * cx),
        ),
        translation=translation,
    )


# ---------------------------------------------------------------------------
# Builder Helper Context
# ---------------------------------------------------------------------------


class _L3Builder:
    def __init__(self, db: LepacyDatabase, epoch_id: int) -> None:
        self.db = db
        self.epoch_id = epoch_id
        self._solids: set[str] = set()
        self._lvols: set[str] = set()

    def solid(
        self,
        name: str,
        shape_type: str,
        params: dict[str, Any],
        source: dict[str, Any] | None = None,
    ) -> str:
        if name not in self._solids:
            self.db.add_solid(
                self.epoch_id,
                Solid(name=name, shape_type=shape_type, params=params, source=source),
            )
            self._solids.add(name)
        return name

    def lvol(
        self,
        name: str,
        subsystem: str,
        solid_name: str,
        material_name: str | None,
        *,
        is_sensitive: bool = False,
        sensitive_type: str | None = None,
        source_path: str | None = None,
    ) -> str:
        if name not in self._lvols:
            self.db.add_logical_volume(
                self.epoch_id,
                LogicalVolume(
                    name=name,
                    subsystem=subsystem,
                    solid_name=solid_name,
                    material_name=material_name,
                    is_sensitive=is_sensitive,
                    sensitive_type=sensitive_type,
                    source_path=source_path,
                ),
            )
            self._lvols.add(name)
        return name

    def place(
        self,
        parent: str | None,
        child: str,
        name: str,
        copy_no: int = 0,
        transform: Transform3D | None = None,
        source_path: str | None = None,
    ) -> None:
        self.db.add_placement(
            self.epoch_id,
            Placement(
                parent_vol_name=parent,
                child_vol_name=child,
                name=name,
                copy_no=copy_no,
                transform=transform if transform is not None else Transform3D.identity(),
                source_path=source_path,
            ),
        )


# ---------------------------------------------------------------------------
# Subdetector Builders
# ---------------------------------------------------------------------------


def _build_beam_pipe(b: _L3Builder, root: str) -> None:
    """Beam pipe (BP): vacuum core + central Be tube + forward stainless tubes."""
    s_vac = b.solid("BP_VAC_S", "tube", {"rmin": 0.0, "rmax": 52.5, "dz": 7500.0})
    lv_vac = b.lvol("BP_VAC", "BP", s_vac, "L3_Vacuum", source_path="/L3/BP/VAC")
    b.place(root, lv_vac, "BP_VAC_0", 0)

    s_be = b.solid("BP_BE_S", "tube", {"rmin": 52.5, "rmax": 54.5, "dz": 1200.0})
    lv_be = b.lvol("BP_BE", "BP", s_be, "L3_Beryllium", source_path="/L3/BP/BE")
    b.place(root, lv_be, "BP_BE_0", 0)

    s_ss = b.solid("BP_SS_S", "tube", {"rmin": 52.5, "rmax": 55.0, "dz": 3150.0})
    lv_ss = b.lvol("BP_SS", "BP", s_ss, "L3_StainlessSteel", source_path="/L3/BP/SS")
    b.place(root, lv_ss, "BP_SS_NEG", 1, Transform3D.translation(0.0, 0.0, -4350.0))
    b.place(root, lv_ss, "BP_SS_POS", 2, Transform3D.translation(0.0, 0.0, +4350.0))


def _build_smd(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Silicon Microvertex Detector (SMD): 2 concentric layers x 12 double-sided Si ladders."""
    layer_specs = [
        ("SMD_L1", 60.0, 12.5, 150.0, 12),
        ("SMD_L2", 77.0, 15.5, 150.0, 12),
    ]
    for prefix, radius, half_w, half_z, n_lad in layer_specs:
        # Active 300 um Silicon wafer
        s_si = b.solid(f"{prefix}_SI_S", "box", {"dx": half_w, "dy": half_z, "dz": 0.15})
        lv_si = b.lvol(
            f"{prefix}_SI",
            "SMD",
            s_si,
            "L3_Silicon",
            is_sensitive=True,
            sensitive_type="tracker",
            source_path=f"/L3/SMD/{prefix}/SI",
        )
        # Carbon-fiber support stave directly behind Si (radius + 0.50 mm)
        s_cf = b.solid(f"{prefix}_CF_S", "box", {"dx": half_w, "dy": half_z, "dz": 0.25})
        lv_cf = b.lvol(f"{prefix}_CF", "SMD", s_cf, "L3_CarbonFiber", source_path=f"/L3/SMD/{prefix}/CF")

        for i in range(n_lad):
            phi = (i + 0.5) * (2.0 * math.pi / n_lad)
            cp, sp = math.cos(phi), math.sin(phi)
            b.place(
                root,
                lv_si,
                f"{prefix}_SI_{i}",
                i,
                _rot_radial_sector(phi, (radius * cp, radius * sp, 0.0)),
            )
            r_cf = radius + 0.50
            b.place(
                root,
                lv_cf,
                f"{prefix}_CF_{i}",
                i,
                _rot_radial_sector(phi, (r_cf * cp, r_cf * sp, 0.0)),
            )

    # Record live DBL3 /DBVS/ALIGNMENT/ALPAR/1 6-DOF alignment in alignments table
    dx, dy, dz, rx, ry, rz = params.smd_alignment_6dof
    b.db.add_alignment(
        b.epoch_id,
        Alignment(
            volume_path="/L3_HALL/SMD",
            transform=_rot_small_xyz(rx, ry, rz, (dx, dy, dz)),
            source={"dbl3_bank": "/DBVS/ALIGNMENT/ALPAR/1", "mode": params.source_mode},
        ),
    )


def _build_tec(b: _L3Builder, root: str) -> None:
    """Time Expansion Chamber (TECI 12 sectors, TECO 24 sectors) + 2-layer Z-Chamber."""
    # Inner carbon-fiber pressure cylinder (r = 84..85.5 mm)
    s_in = b.solid("TEC_WALL_IN_S", "tube", {"rmin": 84.0, "rmax": 85.5, "dz": 495.0})
    lv_in = b.lvol("TEC_WALL_IN", "TEC", s_in, "L3_CarbonFiber", source_path="/L3/TEC/WALL_IN")
    b.place(root, lv_in, "TEC_WALL_IN_0", 0)

    # Inner TEC: 12 azimuthal gas sectors (r = 86..142 mm, |z| <= 490 mm)
    dphi_in = 2.0 * math.pi / 12.0
    s_teci = b.solid(
        "TEC_INNER_SEC_S",
        "tube",
        {"rmin": 86.0, "rmax": 142.0, "dz": 490.0, "phi_start": 0.0, "phi_delta": dphi_in * 0.985},
    )
    lv_teci = b.lvol(
        "TEC_INNER_SEC",
        "TEC",
        s_teci,
        "L3_TEC_Gas",
        is_sensitive=True,
        sensitive_type="tracker",
        source_path="/L3/TEC/TECI",
    )
    for i in range(12):
        b.place(root, lv_teci, f"TEC_INNER_SEC_{i}", i, _rot_z(i * dphi_in))

    # Mid aluminum grid ring (r = 142.2..143.5 mm)
    s_mid = b.solid("TEC_WALL_MID_S", "tube", {"rmin": 142.2, "rmax": 143.5, "dz": 495.0})
    lv_mid = b.lvol("TEC_WALL_MID", "TEC", s_mid, "L3_Aluminum", source_path="/L3/TEC/WALL_MID")
    b.place(root, lv_mid, "TEC_WALL_MID_0", 0)

    # Outer TEC: 24 azimuthal gas sectors (r = 144..468 mm, |z| <= 490 mm)
    dphi_out = 2.0 * math.pi / 24.0
    s_teco = b.solid(
        "TEC_OUTER_SEC_S",
        "tube",
        {"rmin": 144.0, "rmax": 468.0, "dz": 490.0, "phi_start": 0.0, "phi_delta": dphi_out * 0.99},
    )
    lv_teco = b.lvol(
        "TEC_OUTER_SEC",
        "TEC",
        s_teco,
        "L3_TEC_Gas",
        is_sensitive=True,
        sensitive_type="tracker",
        source_path="/L3/TEC/TECO",
    )
    for i in range(24):
        b.place(root, lv_teco, f"TEC_OUTER_SEC_{i}", i, _rot_z(i * dphi_out))

    # Outer pressure vessel wall (r = 468.5..471.0 mm)
    s_out = b.solid("TEC_WALL_OUT_S", "tube", {"rmin": 468.5, "rmax": 471.0, "dz": 495.0})
    lv_out = b.lvol("TEC_WALL_OUT", "TEC", s_out, "L3_Aluminum", source_path="/L3/TEC/WALL_OUT")
    b.place(root, lv_out, "TEC_WALL_OUT_0", 0)

    # 2-layer Z-Chamber (r = 472..484 and 486..498 mm, |z| <= 490 mm)
    for idx, (r0, r1) in enumerate(((472.0, 484.0), (486.0, 498.0))):
        s_zc = b.solid(f"TEC_ZCH_L{idx}_S", "tube", {"rmin": r0, "rmax": r1, "dz": 490.0})
        lv_zc = b.lvol(
            f"TEC_ZCH_L{idx}",
            "TEC",
            s_zc,
            "L3_TEC_Gas",
            is_sensitive=True,
            sensitive_type="tracker",
            source_path=f"/L3/TEC/ZCH/L{idx}",
        )
        b.place(root, lv_zc, f"TEC_ZCH_L{idx}_0", idx)

    # Aluminum endplates (|z| = 496..502 mm)
    s_ep = b.solid("TEC_ENDPLATE_S", "tube", {"rmin": 84.0, "rmax": 500.0, "dz": 3.0})
    lv_ep = b.lvol("TEC_ENDPLATE", "TEC", s_ep, "L3_Aluminum", source_path="/L3/TEC/ENDPLATE")
    b.place(root, lv_ep, "TEC_ENDPLATE_NEG", 1, Transform3D.translation(0.0, 0.0, -499.0))
    b.place(root, lv_ep, "TEC_ENDPLATE_POS", 2, Transform3D.translation(0.0, 0.0, +499.0))


def _build_bgo(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """BGO Electromagnetic Calorimeter: 7,680 barrel + 3,054 endcap pointing crystals."""
    n_phi = params.bgo_barrel_nphi  # 160
    dphi = 2.0 * math.pi / n_phi

    # 1) Barrel: 24 rings (-z) + 24 rings (+z) directly from DBL3 RADIUS & THETA
    halves = [
        ("NEG", params.bgo_barrel_r_front_neg, params.bgo_barrel_r_back_neg, params.bgo_barrel_theta_neg),
        ("POS", params.bgo_barrel_r_front_pos, params.bgo_barrel_r_back_pos, params.bgo_barrel_theta_pos),
    ]
    for side_tag, r_fronts, r_backs, thetas in halves:
        n_rings = len(r_fronts)
        for ri in range(n_rings):
            rf = r_fronts[ri]
            rb = r_backs[ri]
            th = thetas[ri]
            # Neighbor polar spacing dtheta
            if ri == 0:
                dth = abs(thetas[1] - thetas[0])
            elif ri == n_rings - 1:
                dth = abs(thetas[-1] - thetas[-2])
            else:
                dth = 0.5 * min(abs(thetas[ri] - thetas[ri - 1]), abs(thetas[ri + 1] - thetas[ri]))
            # Guard against crossing theta = pi/2 between ring 0 of POS and NEG
            if ri == 0:
                dth = min(dth, 2.0 * abs(th - 0.5 * math.pi) * 0.94)

            length = max(200.0, rb - rf)
            dz = 0.5 * length * 0.992
            r_mid = 0.5 * (rf + rb)
            dx1 = 0.45 * rf * dth
            dx2 = 0.45 * rb * dth
            dy1 = 0.45 * rf * math.sin(th) * dphi
            dy2 = 0.45 * rb * math.sin(th) * dphi

            sname = f"BGO_BAR_{side_tag}_R{ri:02d}_S"
            lvname = f"BGO_BAR_{side_tag}_R{ri:02d}"
            b.solid(
                sname,
                "trd",
                {"dx1": dx1, "dx2": dx2, "dy1": dy1, "dy2": dy2, "dz": dz},
                source={"dbl3_bank": "/DBEC/PHYSICAL_CONS/POSITION/{RADIUS,THETA}", "ring": ri},
            )
            b.lvol(
                lvname,
                "BGO",
                sname,
                "L3_BGO",
                is_sensitive=True,
                sensitive_type="calorimeter",
                source_path=f"/L3/BGO/BARREL/{side_tag}/R{ri:02d}",
            )

            st, ct = math.sin(th), math.cos(th)
            for pi in range(n_phi):
                phi = pi * dphi
                pos = (r_mid * st * math.cos(phi), r_mid * st * math.sin(phi), r_mid * ct)
                b.place(root, lvname, f"{lvname}_P{pi:03d}", pi, _rot_pointing(th, phi, pos))

    # 2) Endcaps: 16 rings x 2 sides = 2 x 1,527 = 3,054 pointing BGO crystals (theta <= 37.8 deg)
    # Uses DBL3 endcap polar angles (rings 2..16 = 15 rings) + innermost ring at 0.195 rad,
    # anchored at |z_front| = 735 mm (NIM A 340) so |z_back| <= 975 mm (clear of SCNT at 1000 mm)
    # and theta <= 37.8 deg (clear of EGAP at 38.6..40.9 deg).
    ec_thetas = list(params.bgo_endcap_theta[2:17]) + [0.1950]
    ec_nphi = [144, 138, 132, 126, 120, 114, 108, 102, 96, 90, 84, 78, 69, 60, 42, 24]
    z_front_ec = 735.0
    xtal_len_ec = 235.0

    for ri, (th_pos, n_p) in enumerate(zip(ec_thetas, ec_nphi)):
        if ri == 0:
            dth = abs(ec_thetas[0] - ec_thetas[1])
        elif ri == len(ec_thetas) - 1:
            dth = abs(ec_thetas[-2] - ec_thetas[-1])
        else:
            dth = 0.5 * min(abs(ec_thetas[ri - 1] - ec_thetas[ri]), abs(ec_thetas[ri] - ec_thetas[ri + 1]))

        rf = z_front_ec / math.cos(th_pos)
        rb = rf + xtal_len_ec
        r_mid = 0.5 * (rf + rb)
        dphi_ec = 2.0 * math.pi / n_p

        dx1 = 0.44 * rf * dth
        dx2 = 0.44 * rb * dth
        dy1 = 0.44 * rf * math.sin(th_pos) * dphi_ec
        dy2 = 0.44 * rb * math.sin(th_pos) * dphi_ec
        dz = 0.5 * xtal_len_ec * 0.992

        sname = f"BGO_EC_R{ri:02d}_S"
        lvname = f"BGO_EC_R{ri:02d}"
        b.solid(sname, "trd", {"dx1": dx1, "dx2": dx2, "dy1": dy1, "dy2": dy2, "dz": dz})
        b.lvol(
            lvname,
            "BGO",
            sname,
            "L3_BGO",
            is_sensitive=True,
            sensitive_type="calorimeter",
            source_path=f"/L3/BGO/ENDCAP/R{ri:02d}",
        )

        for side_idx, sign in ((0, +1), (1, -1)):
            th = th_pos if sign > 0 else (math.pi - th_pos)
            st, ct = math.sin(th), math.cos(th)
            for pi in range(n_p):
                phi = pi * dphi_ec
                pos = (r_mid * st * math.cos(phi), r_mid * st * math.sin(phi), r_mid * ct)
                copy_no = side_idx * 200 + pi
                b.place(root, lvname, f"{lvname}_S{side_idx}_P{pi:03d}", copy_no, _rot_pointing(th, phi, pos))


def _build_egap(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Barrel-Endcap Gap Pb/Scintillating-Fiber Calorimeter (EGAP): 2 x 24 modules."""
    # Driven by DBL3 /DBEC/EGAP/GEOM (R ~ 937 mm, theta ~ 0.694 rad = 39.8 deg)
    r_mid = min(max(params.egap_r_mm, 910.0), 960.0)
    th_pos = min(max(params.egap_theta_rad, 0.696), 0.708)
    dz = 52.0  # 104 mm radial depth
    rf = r_mid - dz
    rb = r_mid + dz
    dth_half = 0.014  # +/- 0.80 deg -> cleanly inside [39.1, 40.7] deg gap, zero corner touch!
    n_mod = 24
    dphi = 2.0 * math.pi / n_mod

    s_egap = b.solid(
        "EGAP_MOD_S",
        "trd",
        {
            "dx1": 0.90 * rf * dth_half,
            "dx2": 0.90 * rb * dth_half,
            "dy1": 0.44 * rf * math.sin(th_pos) * dphi,
            "dy2": 0.44 * rb * math.sin(th_pos) * dphi,
            "dz": dz,
        },
        source={"dbl3_bank": "/DBEC/EGAP/GEOM", "r_mm": r_mid, "theta_rad": th_pos},
    )
    lv_egap = b.lvol(
        "EGAP_MOD",
        "EGAP",
        s_egap,
        "L3_EGAP_PbScint",
        is_sensitive=True,
        sensitive_type="calorimeter",
        source_path="/L3/EGAP/MOD",
    )

    for side_idx, sign in ((0, +1), (1, -1)):
        th = th_pos if sign > 0 else (math.pi - th_pos)
        st, ct = math.sin(th), math.cos(th)
        for mi in range(n_mod):
            phi = (mi + 0.5) * dphi
            pos = (r_mid * st * math.cos(phi), r_mid * st * math.sin(phi), r_mid * ct)
            b.place(root, lv_egap, f"EGAP_S{side_idx}_M{mi:02d}", side_idx * 32 + mi, _rot_pointing(th, phi, pos))


def _build_scnt(b: _L3Builder, root: str) -> None:
    """Scintillation Counters (SCNT): 30 barrel TOF bars + 2 x 16 endcap tiles."""
    # 30 barrel bars at r = 870 mm (r = 865..875 mm), |z| <= 1450 mm
    n_bar = 30
    r_bar = 870.0
    s_bar = b.solid("SCNT_BAR_S", "box", {"dx": 80.0, "dy": 1450.0, "dz": 5.0})
    lv_bar = b.lvol(
        "SCNT_BAR",
        "SCNT",
        s_bar,
        "L3_Scintillator",
        is_sensitive=True,
        sensitive_type="tracker",
        source_path="/L3/SCNT/BARREL",
    )
    for i in range(n_bar):
        phi = i * (2.0 * math.pi / n_bar)
        b.place(
            root,
            lv_bar,
            f"SCNT_BAR_{i:02d}",
            i,
            _rot_radial_sector(phi, (r_bar * math.cos(phi), r_bar * math.sin(phi), 0.0)),
        )

    # 2 x 16 endcap tiles at |z| = 1006 mm (|z| = 1001..1011 mm), r = 440..820 mm
    n_ec = 16
    dphi_ec = 2.0 * math.pi / n_ec
    s_ec = b.solid(
        "SCNT_EC_TILE_S",
        "tube",
        {"rmin": 440.0, "rmax": 820.0, "dz": 5.0, "phi_start": 0.0, "phi_delta": dphi_ec * 0.96},
    )
    lv_ec = b.lvol(
        "SCNT_EC_TILE",
        "SCNT",
        s_ec,
        "L3_Scintillator",
        is_sensitive=True,
        sensitive_type="tracker",
        source_path="/L3/SCNT/ENDCAP",
    )
    for side_idx, z_pos in ((0, -1006.0), (1, +1006.0)):
        for i in range(n_ec):
            b.place(
                root,
                lv_ec,
                f"SCNT_EC_S{side_idx}_{i:02d}",
                side_idx * 32 + i,
                _rot_z(i * dphi_ec, (0.0, 0.0, z_pos)),
            )


def _build_hcal(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Hadron Calorimeter (HCAL): 9 rings x 16 uranium/PWC barrel modules + 3-ring endcaps."""
    # 1) Barrel: template module (r = 885..1790 mm, dz_z = 258 mm), built ONCE & placed 144 times!
    r_in, r_out = 885.0, 1790.0
    r_mid = 0.5 * (r_in + r_out)
    dz_r = 0.5 * (r_out - r_in)  # 452.5 mm radial half-depth
    dx1, dx2 = 172.0, 350.0  # strictly inside 16-sector chord (176 / 356 mm)
    half_z = 258.0  # pitch ~526.6 mm -> >10 mm inter-ring clearance

    s_mod = b.solid(
        "HCAL_BAR_MOD_S",
        "trd",
        {"dx1": dx1, "dx2": dx2, "dy1": half_z, "dy2": half_z, "dz": dz_r},
        source={"dbl3_bank": "/DBHC/HCBAR/HCBGEOM/RINGGEOM"},
    )
    lv_mod = b.lvol("HCAL_BAR_MOD", "HCAL", s_mod, "L3_Brass", source_path="/L3/HCAL/BARREL/MOD")

    # 50 alternating sampling layers inside template module: 5 mm depleted U + 12 mm PWC gas (pitch 17.5 mm)
    n_layers = 50
    pitch = 17.5
    z0 = -0.5 * n_layers * pitch  # -437.5 .. +437.5 mm (strictly inside +/- 452.5 mm!)

    def _dx_at(z_loc: float) -> float:
        frac = (z_loc + dz_r) / (2.0 * dz_r)
        return dx1 + (dx2 - dx1) * frac

    for li in range(n_layers):
        z_base = z0 + li * pitch
        # 5 mm depleted Uranium plate
        z_u = z_base + 2.5
        s_u = b.solid(
            f"HCAL_BAR_U_L{li:02d}_S",
            "trd",
            {
                "dx1": _dx_at(z_u - 2.5) - 2.5,
                "dx2": _dx_at(z_u + 2.5) - 2.5,
                "dy1": half_z - 3.0,
                "dy2": half_z - 3.0,
                "dz": 2.5,
            },
        )
        lv_u = b.lvol(f"HCAL_BAR_U_L{li:02d}", "HCAL", s_u, "L3_DepletedUranium")
        b.place(lv_mod, lv_u, f"HCAL_BAR_U_L{li:02d}", li, Transform3D.translation(0.0, 0.0, z_u))

        # 10 mm PWC active gas layer
        z_g = z_base + 11.0
        s_g = b.solid(
            f"HCAL_BAR_GAS_L{li:02d}_S",
            "trd",
            {
                "dx1": _dx_at(z_g - 5.0) - 2.5,
                "dx2": _dx_at(z_g + 5.0) - 2.5,
                "dy1": half_z - 3.0,
                "dy2": half_z - 3.0,
                "dz": 5.0,
            },
        )
        lv_g = b.lvol(
            f"HCAL_BAR_GAS_L{li:02d}",
            "HCAL",
            s_g,
            "L3_HCAL_Gas",
            is_sensitive=True,
            sensitive_type="calorimeter",
            source_path=f"/L3/HCAL/BARREL/GAS/L{li:02d}",
        )
        b.place(lv_mod, lv_g, f"HCAL_BAR_GAS_L{li:02d}", li, Transform3D.translation(0.0, 0.0, z_g))

    # Place 9 rings (at exact DBL3 RINGGEOM z-centers) x 16 azimuthal modules
    for ri, z_ring in enumerate(params.hcal_ring_z_mm):
        for mi in range(16):
            phi = (mi + 0.5) * (2.0 * math.pi / 16.0)
            pos = (r_mid * math.cos(phi), r_mid * math.sin(phi), z_ring)
            b.place(root, lv_mod, f"HCAL_BAR_R{ri}_M{mi:02d}", ri * 16 + mi, _rot_radial_sector(phi, pos))

    # Record global HCAL BARPOS survey shift in alignments table
    bx, by, bz = params.hcal_barpos_shift_mm
    b.db.add_alignment(
        b.epoch_id,
        Alignment(
            volume_path="/L3_HALL/HCAL_BARREL",
            transform=Transform3D.translation(bx, by, bz),
            source={"dbl3_bank": "/DBHC/HCBAR/HCBGEOM/BARPOS", "mode": params.source_mode},
        ),
    )

    # 2) Endcaps (HC1, HC2, HC3): 3 concentric rings inside barrel bore (r = 250..850 mm, |z| = 1055..2350 mm)
    ec_rings = [
        ("HC1", 250.0, 445.0, 1055.0, 2345.0),
        ("HC2", 450.0, 645.0, 1055.0, 2345.0),
        ("HC3", 650.0, 845.0, 1055.0, 2345.0),
    ]
    dphi_ec = 2.0 * math.pi / 12.0
    for rtag, r0, r1, z_min, z_max in ec_rings:
        dz_ec = 0.5 * (z_max - z_min)
        z_mid = 0.5 * (z_min + z_max)
        s_ring = b.solid(
            f"HCAL_{rtag}_SEC_S",
            "tube",
            {"rmin": r0, "rmax": r1, "dz": dz_ec, "phi_start": 0.0, "phi_delta": dphi_ec * 0.98},
        )
        lv_ring = b.lvol(f"HCAL_{rtag}_SEC", "HCAL", s_ring, "L3_Brass", source_path=f"/L3/HCAL/ENDCAP/{rtag}")

        # 36 alternating depleted-U + active PWC gas slices along z inside each endcap sector
        n_ec_layers = 36
        ec_pitch = (2.0 * dz_ec - 20.0) / n_ec_layers
        ec_z0 = -0.5 * n_ec_layers * ec_pitch
        s_u_ec = b.solid(
            f"HCAL_{rtag}_U_S",
            "tube",
            {"rmin": r0 + 2.0, "rmax": r1 - 2.0, "dz": 2.5, "phi_start": 0.003, "phi_delta": dphi_ec * 0.96},
        )
        lv_u_ec = b.lvol(f"HCAL_{rtag}_U", "HCAL", s_u_ec, "L3_DepletedUranium")
        s_g_ec = b.solid(
            f"HCAL_{rtag}_GAS_S",
            "tube",
            {"rmin": r0 + 2.0, "rmax": r1 - 2.0, "dz": 5.0, "phi_start": 0.003, "phi_delta": dphi_ec * 0.96},
        )
        lv_g_ec = b.lvol(
            f"HCAL_{rtag}_GAS",
            "HCAL",
            s_g_ec,
            "L3_HCAL_Gas",
            is_sensitive=True,
            sensitive_type="calorimeter",
            source_path=f"/L3/HCAL/ENDCAP/{rtag}/GAS",
        )
        for li in range(n_ec_layers):
            zl = ec_z0 + li * ec_pitch
            b.place(lv_ring, lv_u_ec, f"HCAL_{rtag}_U_{li:02d}", li, Transform3D.translation(0.0, 0.0, zl + 3.0))
            b.place(lv_ring, lv_g_ec, f"HCAL_{rtag}_GAS_{li:02d}", li, Transform3D.translation(0.0, 0.0, zl + 13.0))

        for side_idx, sign in ((0, -1.0), (1, +1.0)):
            for si in range(12):
                b.place(
                    root,
                    lv_ring,
                    f"HCAL_{rtag}_S{side_idx}_P{si:02d}",
                    side_idx * 16 + si,
                    _rot_z(si * dphi_ec, (0.0, 0.0, sign * z_mid)),
                )


def _build_muft(b: _L3Builder, root: str) -> None:
    """Active Muon Filter (MUFT): 8 octants inside Support Tube (r = 1840..2005 mm, |z| <= 1990 mm)."""
    # Inner face (1840 mm) clears HCAL outer corner (sqrt(1790^2 + 350^2) = 1823.9 mm);
    # Outer corner (sqrt(2005^2 + 740^2) = 2137.2 mm) clears STUB inner radius (2165 mm).
    r_in, r_out = 1840.0, 2005.0
    r_mid = 0.5 * (r_in + r_out)
    dz_r = 0.5 * (r_out - r_in)  # 82.5 mm
    half_z = 1990.0
    dx1, dx2 = 680.0, 740.0

    s_oct = b.solid("MUFT_OCT_S", "trd", {"dx1": dx1, "dx2": dx2, "dy1": half_z, "dy2": half_z, "dz": dz_r})
    lv_oct = b.lvol("MUFT_OCT", "MUFT", s_oct, "L3_Air", source_path="/L3/MUFT/OCT")

    def _dx_at(z_loc: float) -> float:
        return dx1 + (dx2 - dx1) * (z_loc + dz_r) / (2.0 * dz_r)

    # 6 brass absorber plates (11 mm each = 66 mm brass) interleaved with 5 active PWC gas layers (14 mm)
    z_cursor = -77.0
    for li in range(6):
        z_br = z_cursor + 5.5
        s_br = b.solid(
            f"MUFT_BRASS_L{li}_S",
            "trd",
            {
                "dx1": _dx_at(z_br - 5.5) - 3.0,
                "dx2": _dx_at(z_br + 5.5) - 3.0,
                "dy1": half_z - 5.0,
                "dy2": half_z - 5.0,
                "dz": 5.5,
            },
        )
        lv_br = b.lvol(f"MUFT_BRASS_L{li}", "MUFT", s_br, "L3_Brass")
        b.place(lv_oct, lv_br, f"MUFT_BRASS_L{li}", li, Transform3D.translation(0.0, 0.0, z_br))
        z_cursor += 13.0
        if li < 5:
            z_g = z_cursor + 7.0
            s_g = b.solid(
                f"MUFT_GAS_L{li}_S",
                "trd",
                {
                    "dx1": _dx_at(z_g - 7.0) - 3.0,
                    "dx2": _dx_at(z_g + 7.0) - 3.0,
                    "dy1": half_z - 5.0,
                    "dy2": half_z - 5.0,
                    "dz": 7.0,
                },
            )
            lv_g = b.lvol(
                f"MUFT_GAS_L{li}",
                "MUFT",
                s_g,
                "L3_HCAL_Gas",
                is_sensitive=True,
                sensitive_type="calorimeter",
                source_path=f"/L3/MUFT/GAS/L{li}",
            )
            b.place(lv_oct, lv_g, f"MUFT_GAS_L{li}", li, Transform3D.translation(0.0, 0.0, z_g))
            z_cursor += 16.0

    for oi in range(8):
        phi = oi * (math.pi / 4.0)
        pos = (r_mid * math.cos(phi), r_mid * math.sin(phi), 0.0)
        b.place(root, lv_oct, f"MUFT_OCT_{oi}", oi, _rot_radial_sector(phi, pos))


def _build_support_tube(b: _L3Builder, root: str) -> None:
    """Stainless steel Support Tube (STUB): r = 2165..2225 mm, |z| <= 4450 mm."""
    s_stub = b.solid("STUB_TUBE_S", "tube", {"rmin": 2165.0, "rmax": 2225.0, "dz": 4450.0})
    lv_stub = b.lvol("STUB_TUBE", "STUB", s_stub, "L3_StainlessSteel", source_path="/L3/STUB")
    b.place(root, lv_stub, "STUB_TUBE_0", 0)


def _build_mub(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Barrel Precision Muon Spectrometer (MUB): 2 wheels x 8 octants at DBL3 survey radii."""
    r_mi = params.mub_r_mi_mm  # ~2730 mm
    r_mm = params.mub_r_mm_mm  # ~3756 mm
    r_mo = params.mub_r_mo_mm  # ~5225 mm
    half_z = 2720.0  # 5440 mm chamber length per wheel; wheel centers at +/-2800 mm -> |z| <= 5520 mm

    mi_hw = params.mub_mi_half_w_mm  # 812.0 mm
    mm_hw = 0.5 * (params.mub_mm_outer_x_mm - params.mub_mm_inner_x_mm)  # 609.0 mm
    mm_xc = 0.5 * (params.mub_mm_outer_x_mm + params.mub_mm_inner_x_mm)  # 710.5 mm
    mo_hw = 0.5 * (params.mub_mo_outer_x_mm - params.mub_mo_inner_x_mm)  # 913.5 mm
    mo_xc = 0.5 * (params.mub_mo_outer_x_mm + params.mub_mo_inner_x_mm)  # 1015.0 mm

    # Template assembly for a single octant (built once, placed 16 times!)
    s_assy = b.solid("MUB_OCT_ASSY_S", "assembly", {})
    lv_assy = b.lvol("MUB_OCT_ASSY", "MUB", s_assy, None, source_path="/L3/MUB/OCTANT")

    # MI P-chamber + inner/outer Z-chambers
    s_mi = b.solid("MUB_MI_P_S", "box", {"dx": mi_hw, "dy": half_z, "dz": 110.0})
    lv_mi = b.lvol("MUB_MI_P", "MUB", s_mi, "L3_Muon_Gas", is_sensitive=True, sensitive_type="tracker", source_path="/L3/MUB/MI")
    b.place(lv_assy, lv_mi, "MUB_MI_P_0", 0, Transform3D.translation(0.0, 0.0, r_mi))

    s_miz = b.solid("MUB_MI_Z_S", "box", {"dx": mi_hw, "dy": half_z, "dz": 20.0})
    lv_miz = b.lvol("MUB_MI_Z", "MUB", s_miz, "L3_Muon_Gas", is_sensitive=True, sensitive_type="tracker", source_path="/L3/MUB/MIZ")
    b.place(lv_assy, lv_miz, "MUB_MI_Z_IN", 1, Transform3D.translation(0.0, 0.0, r_mi - 135.0))
    b.place(lv_assy, lv_miz, "MUB_MI_Z_OUT", 2, Transform3D.translation(0.0, 0.0, r_mi + 135.0))

    # MM twin P-chambers
    s_mm = b.solid("MUB_MM_P_S", "box", {"dx": mm_hw, "dy": half_z, "dz": 150.0})
    lv_mm = b.lvol("MUB_MM_P", "MUB", s_mm, "L3_Muon_Gas", is_sensitive=True, sensitive_type="tracker", source_path="/L3/MUB/MM")
    b.place(lv_assy, lv_mm, "MUB_MM_P_L", 0, Transform3D.translation(-mm_xc, 0.0, r_mm))
    b.place(lv_assy, lv_mm, "MUB_MM_P_R", 1, Transform3D.translation(+mm_xc, 0.0, r_mm))

    # MO twin P-chambers + Z-chambers
    s_mo = b.solid("MUB_MO_P_S", "box", {"dx": mo_hw, "dy": half_z, "dz": 110.0})
    lv_mo = b.lvol("MUB_MO_P", "MUB", s_mo, "L3_Muon_Gas", is_sensitive=True, sensitive_type="tracker", source_path="/L3/MUB/MO")
    b.place(lv_assy, lv_mo, "MUB_MO_P_L", 0, Transform3D.translation(-mo_xc, 0.0, r_mo))
    b.place(lv_assy, lv_mo, "MUB_MO_P_R", 1, Transform3D.translation(+mo_xc, 0.0, r_mo))

    s_moz = b.solid("MUB_MO_Z_S", "box", {"dx": mo_hw, "dy": half_z, "dz": 20.0})
    lv_moz = b.lvol("MUB_MO_Z", "MUB", s_moz, "L3_Muon_Gas", is_sensitive=True, sensitive_type="tracker", source_path="/L3/MUB/MOZ")
    for idx, (xs, zs) in enumerate(((-mo_xc, r_mo - 135.0), (+mo_xc, r_mo - 135.0), (-mo_xc, r_mo + 135.0), (+mo_xc, r_mo + 135.0))):
        b.place(lv_assy, lv_moz, f"MUB_MO_Z_{idx}", idx, Transform3D.translation(xs, 0.0, zs))

    # Place 2 wheels (+/-2800 mm) x 8 octants = 16 octants
    for wi, z_wheel in enumerate((-2800.0, +2800.0)):
        for oi in range(8):
            phi = oi * (math.pi / 4.0)
            b.place(
                root,
                lv_assy,
                f"MUB_W{wi}_OCT{oi}",
                wi * 8 + oi,
                _rot_radial_sector(phi, (0.0, 0.0, z_wheel)),
            )


def _build_magnet(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Octagonal 0.5 T warm Al solenoid coil, ~7,800 t iron yoke, and endcap doors (MAGN)."""
    phi_start = -math.pi / 8.0
    phi_delta = 2.0 * math.pi

    # Octagonal aluminum coil (inscribed rmin = 5930 mm, rmax = 6820 mm, |z| <= 5800 mm)
    s_coil = b.solid(
        "MAGN_COIL_S",
        "polyhedra",
        {
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "num_sides": 8,
            "z": [-5800.0, 5800.0],
            "rmin": [5930.0, 5930.0],
            "rmax": [6820.0, 6820.0],
        },
    )
    lv_coil = b.lvol("MAGN_COIL", "MAGN", s_coil, "L3_Aluminum", source_path="/L3/MAGN/COIL")
    b.place(root, lv_coil, "MAGN_COIL_0", 0)

    # Octagonal iron return yoke (inscribed rmin = 6840 mm, rmax = 7900 mm, |z| <= 6800 mm)
    s_yoke = b.solid(
        "MAGN_YOKE_S",
        "polyhedra",
        {
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "num_sides": 8,
            "z": [-6800.0, 6800.0],
            "rmin": [6840.0, 6840.0],
            "rmax": [7900.0, 7900.0],
        },
    )
    lv_yoke = b.lvol("MAGN_YOKE", "MAGN", s_yoke, "L3_Iron", source_path="/L3/MAGN/YOKE")
    b.place(root, lv_yoke, "MAGN_YOKE_0", 0)

    # Magnet iron doors (+/-z: |z| = 6150..6750 mm, bore rmin = 1380 mm from DBL3 FB/GEOCHAM)
    r_bore = min(max(params.muf_r_in_mm, 1300.0), 1450.0)
    s_door = b.solid(
        "MAGN_DOOR_S",
        "polyhedra",
        {
            "phi_start": phi_start,
            "phi_delta": phi_delta,
            "num_sides": 8,
            "z": [-300.0, 300.0],
            "rmin": [r_bore, r_bore],
            "rmax": [6820.0, 6820.0],
        },
    )
    lv_door = b.lvol("MAGN_DOOR", "MAGN", s_door, "L3_Iron", source_path="/L3/MAGN/DOOR")
    b.place(root, lv_door, "MAGN_DOOR_NEG", 1, Transform3D.translation(0.0, 0.0, -6450.0))
    b.place(root, lv_door, "MAGN_DOOR_POS", 2, Transform3D.translation(0.0, 0.0, +6450.0))


def _build_muf(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Forward-Backward Muon Spectrometer (MUF): 96 chambers (FI, FM, FO x 16 sectors x 2 sides)."""
    r_in = min(max(params.muf_r_in_mm + 20.0, 1400.0), 1500.0)
    r_out = min(r_in + params.muf_chamber_len_mm, 4550.0)
    r_mid = 0.5 * (r_in + r_out)
    dz_r = 0.5 * (r_out - r_in)
    dx1 = r_in * math.tan(math.pi / 16.0) * 0.94
    dx2 = r_out * math.tan(math.pi / 16.0) * 0.94

    s_ch = b.solid(
        "MUF_CHAMBER_S",
        "trd",
        {"dx1": dx1, "dx2": dx2, "dy1": 90.0, "dy2": 90.0, "dz": dz_r},
        source={"dbl3_bank": "/DBMU/CONSTANT/FB/GEOCHAM/1"},
    )
    lv_ch = b.lvol(
        "MUF_CHAMBER",
        "MUF",
        s_ch,
        "L3_Muon_Gas",
        is_sensitive=True,
        sensitive_type="tracker",
        source_path="/L3/MUF/CHAMBER",
    )

    # FI (inside door |z|=5940), FM (outside door |z|=6920), FO (outer |z|=7200)
    layer_z = [("FI", 5940.0), ("FM", 6920.0), ("FO", 7200.0)]
    for li, (ltag, z_abs) in enumerate(layer_z):
        for side_idx, sign in ((0, -1.0), (1, +1.0)):
            for si in range(16):
                phi = (si + 0.5) * (2.0 * math.pi / 16.0)
                pos = (r_mid * math.cos(phi), r_mid * math.sin(phi), sign * z_abs)
                copy_no = (side_idx * 3 + li) * 16 + si
                b.place(root, lv_ch, f"MUF_{ltag}_S{side_idx}_P{si:02d}", copy_no, _rot_radial_sector(phi, pos))


def _build_slum(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """Silicon Luminosity Tracker (SLUM): 3 silicon layers x 32 sectors per side."""
    n_sec = max(16, int(round(360.0 / params.slum_sector_deg)))  # 32 sectors (11.25 deg)
    dphi = 2.0 * math.pi / n_sec
    z_outer = min(max(params.slum_z_mm, 2660.0), 2710.0)
    z_layers = [z_outer - 70.0, z_outer - 35.0, z_outer]  # e.g. 2630, 2665, 2700 mm

    s_wafer = b.solid(
        "SLUM_WAFER_S",
        "tube",
        {"rmin": 68.0, "rmax": 188.0, "dz": 0.15, "phi_start": 0.0, "phi_delta": dphi * 0.96},
        source={"dbl3_bank": "/DBFL/SILICON/GEOMETRY/1"},
    )
    lv_wafer = b.lvol(
        "SLUM_WAFER",
        "SLUM",
        s_wafer,
        "L3_Silicon",
        is_sensitive=True,
        sensitive_type="tracker",
        source_path="/L3/SLUM/WAFER",
    )

    for side_idx, sign in ((0, -1.0), (1, +1.0)):
        for li, z_abs in enumerate(z_layers):
            for si in range(n_sec):
                copy_no = (side_idx * 3 + li) * n_sec + si
                b.place(
                    root,
                    lv_wafer,
                    f"SLUM_S{side_idx}_L{li}_P{si:02d}",
                    copy_no,
                    _rot_z(si * dphi, (0.0, 0.0, sign * z_abs)),
                )


def _build_lumi(b: _L3Builder, root: str, params: L3DBL3Params) -> None:
    """BGO Luminosity Monitor (LUMI): 2 x 304 BGO crystals centered at DBL3 survey |z|."""
    r_in = min(max(params.lumi_r_in_mm, 64.0), 75.0)  # 68.0 mm
    r_out = r_in + 123.0  # 191.0 mm
    z_center = min(max(params.lumi_z_center_mm, 2840.0), 2900.0)  # 2868.38 mm
    dz = 128.0  # 256 mm crystal length -> |z| = 2740.4..2996.4 mm (cleanly behind SLUM <= 2701 mm!)

    # 8 radial rings with exact 304 crystals per side (24+28+32+36+40+44+48+52 = 304)
    ring_nphi = [24, 28, 32, 36, 40, 44, 48, 52]
    dr = (r_out - r_in) / len(ring_nphi)
    for ri, n_p in enumerate(ring_nphi):
        r0 = r_in + ri * dr + 0.3
        r1 = r_in + (ri + 1) * dr - 0.3
        dphi = 2.0 * math.pi / n_p
        sname = f"LUMI_XTAL_R{ri}_S"
        lvname = f"LUMI_XTAL_R{ri}"
        b.solid(
            sname,
            "tube",
            {"rmin": r0, "rmax": r1, "dz": dz, "phi_start": 0.0, "phi_delta": dphi * 0.96},
            source={"dbl3_bank": "/DBFL/BGO/SURVEY/1", "ring": ri},
        )
        b.lvol(
            lvname,
            "LUMI",
            sname,
            "L3_BGO",
            is_sensitive=True,
            sensitive_type="calorimeter",
            source_path=f"/L3/LUMI/R{ri}",
        )
        for side_idx, sign in ((0, -1.0), (1, +1.0)):
            for pi in range(n_p):
                copy_no = side_idx * 64 + pi
                b.place(
                    root,
                    lvname,
                    f"{lvname}_S{side_idx}_P{pi:02d}",
                    copy_no,
                    _rot_z(pi * dphi, (0.0, 0.0, sign * z_center)),
                )


# ---------------------------------------------------------------------------
# Top-Level Entry Point
# ---------------------------------------------------------------------------


def populate_l3_geometry(
    db: LepacyDatabase,
    epoch_id: int,
    params: L3DBL3Params,
    *,
    has_smd: bool = True,
    has_slum: bool = True,
    has_muf: bool = True,
    has_egap: bool = True,
) -> list[str]:
    """Build the complete L3 geometry hierarchy & 0.5 T solenoid inside ``db``."""
    b = _L3Builder(db, epoch_id)

    # Transparent root air volume (unwrapped per-subdetector in L3.xml, loaded directly in lepacy_dd4hep_check)
    s_root = b.solid("L3_HALL_S", "box", {"dx": 9500.0, "dy": 9500.0, "dz": 9500.0})
    lv_root = b.lvol("L3_HALL", "HALL", s_root, "L3_Air", source_path="/L3_HALL")
    b.place(None, lv_root, "L3_HALL_0", 0)

    subsystems: list[str] = ["BP", "TEC", "BGO", "SCNT", "HCAL", "MUFT", "STUB", "MUB", "LUMI", "MAGN"]

    _build_beam_pipe(b, lv_root)
    if has_smd:
        _build_smd(b, lv_root, params)
        subsystems.insert(1, "SMD")
    _build_tec(b, lv_root)
    _build_bgo(b, lv_root, params)
    if has_egap:
        _build_egap(b, lv_root, params)
        subsystems.append("EGAP")
    _build_scnt(b, lv_root)
    _build_hcal(b, lv_root, params)
    _build_muft(b, lv_root)
    _build_support_tube(b, lv_root)
    _build_mub(b, lv_root, params)
    _build_magnet(b, lv_root, params)
    if has_muf:
        _build_muf(b, lv_root, params)
        subsystems.append("MUF")
    if has_slum:
        _build_slum(b, lv_root, params)
        subsystems.append("SLUM")
    _build_lumi(b, lv_root, params)

    # Uniform 0.50 T solenoid inside the octagonal coil bore (encloses barrel muon spectrometer!)
    db.add_magnetic_field(
        epoch_id,
        MagneticField(
            name="L3_Solenoid",
            field_type="solenoid_uniform",
            bx=0.0,
            by=0.0,
            bz=0.50,
            r_max_mm=5930.0,
            z_min_mm=-5800.0,
            z_max_mm=5800.0,
            params={"ref": "NIM A 289 (1990) warm aluminum octagonal 0.5 T solenoid"},
        ),
    )

    return subsystems
