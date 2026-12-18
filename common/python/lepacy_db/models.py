"""Data models and rigid transform helpers for the LEPacy SQLite geometry DB."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

SCHEMA_VERSION = "0.1.0"

VALID_EXPERIMENTS = ("aleph", "delphi", "l3", "opal", "test")
VALID_MATERIAL_STATES = ("solid", "liquid", "gas", "vacuum", "unknown")
VALID_FRAC_TYPES = ("atom", "mass", "volume")
VALID_COMPONENT_TYPES = ("element", "material")
VALID_BOOLEAN_OPS = ("union", "subtraction", "intersection")
VALID_ONLY_FLAGS = ("ONLY", "MANY")
VALID_MODES = ("both", "raw", "clean")
VALID_FIELD_TYPES = ("solenoid_uniform", "map_rz", "map_3d", "quadrupole", "custom")


@dataclass(frozen=True)
class Transform3D:
    """Active local-to-parent rigid transform: x_parent = R * x_child + t (mm)."""

    tx: float = 0.0
    ty: float = 0.0
    tz: float = 0.0
    r00: float = 1.0
    r01: float = 0.0
    r02: float = 0.0
    r10: float = 0.0
    r11: float = 1.0
    r12: float = 0.0
    r20: float = 0.0
    r21: float = 0.0
    r22: float = 1.0

    @classmethod
    def identity(cls) -> "Transform3D":
        return cls()

    @classmethod
    def translation(cls, tx: float, ty: float, tz: float) -> "Transform3D":
        return cls(tx=tx, ty=ty, tz=tz)

    @classmethod
    def from_matrix(
        cls,
        rot: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
        translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> "Transform3D":
        return cls(
            tx=float(translation[0]),
            ty=float(translation[1]),
            tz=float(translation[2]),
            r00=float(rot[0][0]),
            r01=float(rot[0][1]),
            r02=float(rot[0][2]),
            r10=float(rot[1][0]),
            r11=float(rot[1][1]),
            r12=float(rot[1][2]),
            r20=float(rot[2][0]),
            r21=float(rot[2][1]),
            r22=float(rot[2][2]),
        )

    @classmethod
    def from_euler_zxz(
        cls,
        phi_rad: float,
        theta_rad: float,
        psi_rad: float,
        translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> "Transform3D":
        """Build active R = Rz(phi) * Rx(theta) * Rz(psi) with translation (mm)."""
        c1, s1 = math.cos(phi_rad), math.sin(phi_rad)
        c2, s2 = math.cos(theta_rad), math.sin(theta_rad)
        c3, s3 = math.cos(psi_rad), math.sin(psi_rad)
        return cls(
            tx=float(translation[0]),
            ty=float(translation[1]),
            tz=float(translation[2]),
            r00=c1 * c3 - s1 * c2 * s3,
            r01=-c1 * s3 - s1 * c2 * c3,
            r02=s1 * s2,
            r10=s1 * c3 + c1 * c2 * s3,
            r11=-s1 * s3 + c1 * c2 * c3,
            r12=-c1 * s2,
            r20=s2 * s3,
            r21=s2 * c3,
            r22=c2,
        )

    @classmethod
    def from_geant3_angles(
        cls,
        theta1_deg: float,
        phi1_deg: float,
        theta2_deg: float,
        phi2_deg: float,
        theta3_deg: float,
        phi3_deg: float,
        translation: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> "Transform3D":
        """Build active local-to-parent transform from GEANT3 GSROTM 6 angles (deg)."""
        t1, p1 = math.radians(theta1_deg), math.radians(phi1_deg)
        t2, p2 = math.radians(theta2_deg), math.radians(phi2_deg)
        t3, p3 = math.radians(theta3_deg), math.radians(phi3_deg)
        return cls(
            tx=float(translation[0]),
            ty=float(translation[1]),
            tz=float(translation[2]),
            r00=math.sin(t1) * math.cos(p1),
            r01=math.sin(t2) * math.cos(p2),
            r02=math.sin(t3) * math.cos(p3),
            r10=math.sin(t1) * math.sin(p1),
            r11=math.sin(t2) * math.sin(p2),
            r12=math.sin(t3) * math.sin(p3),
            r20=math.cos(t1),
            r21=math.cos(t2),
            r22=math.cos(t3),
        )

    def rotation_matrix(self) -> tuple[tuple[float, float, float], ...]:
        return (
            (self.r00, self.r01, self.r02),
            (self.r10, self.r11, self.r12),
            (self.r20, self.r21, self.r22),
        )

    def determinant(self) -> float:
        return (
            self.r00 * (self.r11 * self.r22 - self.r12 * self.r21)
            - self.r01 * (self.r10 * self.r22 - self.r12 * self.r20)
            + self.r02 * (self.r10 * self.r21 - self.r11 * self.r20)
        )

    def orthogonality_error(self) -> float:
        """Return max |R^T R - I| entrywise error."""
        r = self.rotation_matrix()
        max_err = 0.0
        for i in range(3):
            for j in range(3):
                dot = r[0][i] * r[0][j] + r[1][i] * r[1][j] + r[2][i] * r[2][j]
                target = 1.0 if i == j else 0.0
                err = abs(dot - target)
                if err > max_err:
                    max_err = err
        return max_err

    def is_orthogonal(self, tol: float = 1e-4) -> bool:
        return self.orthogonality_error() <= tol

    def apply(self, point: tuple[float, float, float]) -> tuple[float, float, float]:
        x, y, z = point
        return (
            self.r00 * x + self.r01 * y + self.r02 * z + self.tx,
            self.r10 * x + self.r11 * y + self.r12 * z + self.ty,
            self.r20 * x + self.r21 * y + self.r22 * z + self.tz,
        )

    def as_sql_tuple(self) -> tuple[float, ...]:
        return (
            self.tx,
            self.ty,
            self.tz,
            self.r00,
            self.r01,
            self.r02,
            self.r10,
            self.r11,
            self.r12,
            self.r20,
            self.r21,
            self.r22,
        )


@dataclass
class Epoch:
    experiment: str
    tag: str
    description: str = ""
    valid_from: str | None = None
    valid_to: str | None = None
    run_min: int | None = None
    run_max: int | None = None
    setup_codes: dict[str, int] | None = None
    source_info: str = ""
    id: int | None = None


@dataclass
class Element:
    symbol: str
    name: str
    z: float
    a: float
    id: int | None = None


@dataclass
class MaterialComponent:
    component_type: str  # 'element' | 'material'
    component_name: str
    fraction: float
    frac_type: str  # 'atom' | 'mass' | 'volume'


@dataclass
class Material:
    name: str
    density_g_cm3: float
    state: str = "unknown"
    z_eff: float | None = None
    a_eff: float | None = None
    radlen_mm: float | None = None
    intlen_mm: float | None = None
    is_mixture: bool = False
    components: list[MaterialComponent] = field(default_factory=list)
    source: dict[str, Any] | None = None
    id: int | None = None


@dataclass
class TrackingMedium:
    name: str
    material_name: str
    is_sensitive: bool = False
    field_flag: int = 0
    field_max_t: float = 0.0
    tmaxfd_deg: float | None = None
    stemax_mm: float | None = None
    deemax: float | None = None
    epsil_mm: float | None = None
    stmin_mm: float | None = None
    params: dict[str, Any] | None = None
    source: dict[str, Any] | None = None
    id: int | None = None


@dataclass
class Solid:
    name: str
    shape_type: str
    params: dict[str, Any] = field(default_factory=dict)
    source_shape: str | None = None
    source: dict[str, Any] | None = None
    id: int | None = None


@dataclass
class BooleanOp:
    solid_name: str
    op: str  # 'union' | 'subtraction' | 'intersection'
    left_solid_name: str
    right_solid_name: str
    transform: Transform3D = field(default_factory=Transform3D.identity)


@dataclass
class LogicalVolume:
    name: str
    subsystem: str
    solid_name: str
    material_name: str | None = None  # None allowed only for 'assembly' solids
    medium_name: str | None = None
    is_sensitive: bool = False
    sensitive_type: str | None = None
    vis_attrs: dict[str, Any] | None = None
    division: dict[str, Any] | None = None
    source_path: str | None = None
    source: dict[str, Any] | None = None
    id: int | None = None


@dataclass
class Placement:
    child_vol_name: str
    name: str
    parent_vol_name: str | None = None  # None for root world/envelope
    copy_no: int = 0
    transform: Transform3D = field(default_factory=Transform3D.identity)
    only_flag: str = "ONLY"
    mode: str = "both"
    source_path: str | None = None
    source: dict[str, Any] | None = None
    id: int | None = None


@dataclass
class Alignment:
    volume_path: str
    transform: Transform3D = field(default_factory=Transform3D.identity)
    valid_from: str | None = None
    valid_to: str | None = None
    run_min: int | None = None
    run_max: int | None = None
    source: dict[str, Any] | None = None
    id: int | None = None


@dataclass
class SensingDevice:
    subdetector: str
    device_type: str
    params: dict[str, Any]
    logical_vol_name: str | None = None
    n_channels: int | None = None
    source_path: str | None = None
    id: int | None = None


@dataclass
class MagneticField:
    name: str
    field_type: str
    bx: float = 0.0
    by: float = 0.0
    bz: float = 0.0
    r_max_mm: float | None = None
    z_min_mm: float | None = None
    z_max_mm: float | None = None
    map_uri: str | None = None
    params: dict[str, Any] | None = None
    id: int | None = None
