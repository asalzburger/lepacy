"""Virtual GEANT3 geometry recorder emitting directly to LEPacy canonical SQLite.

Implements Python equivalents of the core GEANT3 geometry/material API used by
ALEPH's GALEPH (``GMATE``, ``GSMATE``, ``GSMIXT``, ``AGMIX``, ``GSTMED``,
``GSROTM``, ``GSVOLU``, ``GSPOS``, ``GSDVN``/``GSDVT``) and lowers all 7 ALEPH
GEANT3 shape primitives (``TUBE``, ``TUBS``, ``PCON``, ``BOX``, ``TRD1``,
``TRAP``, ``PARA``) to canonical ``lepacy_db`` units (``mm``, ``rad``, ``g/cm3``,
``T``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lepacy_db.database import LepacyDatabase
from lepacy_db.models import (
    Element,
    Epoch,
    LogicalVolume,
    MagneticField,
    Material,
    MaterialComponent,
    Placement,
    Solid,
    TrackingMedium,
    Transform3D,
)

CM_TO_MM = 10.0
DEG_TO_RAD = math.pi / 180.0


# Standard GEANT3 GMATE materials (1..16) with exact GEANT3 spellings
# (e.g. 'BERILLIUM', 'ALUMINIUM') referenced by ALEPH ADBSCONS banks.
GMATE_STANDARD: tuple[tuple[int, str, float, float, float, float, float], ...] = (
    (1, "HYDROGEN", 1.01, 1.0, 0.0708, 865.0, 790.0),
    (2, "DEUTERIUM", 2.01, 1.0, 0.162, 757.0, 342.0),
    (3, "HELIUM", 4.00, 2.0, 0.125, 755.0, 478.0),
    (4, "LITHIUM", 6.94, 3.0, 0.534, 155.0, 120.6),
    (5, "BERILLIUM", 9.01, 4.0, 1.848, 35.3, 40.7),
    (6, "CARBON", 12.01, 6.0, 2.265, 18.8, 49.9),
    (7, "NITROGEN", 14.01, 7.0, 0.808, 44.5, 99.4),
    (8, "NEON", 20.18, 10.0, 1.207, 24.0, 74.9),
    (9, "ALUMINIUM", 26.98, 13.0, 2.70, 8.9, 39.4),
    (10, "IRON", 55.85, 26.0, 7.87, 1.76, 16.77),
    (11, "COPPER", 63.54, 29.0, 8.96, 1.43, 15.06),
    (12, "TUNGSTEN", 183.85, 74.0, 19.3, 0.35, 9.58),
    (13, "LEAD", 207.19, 82.0, 11.35, 0.56, 17.09),
    (14, "URANIUM", 238.03, 92.0, 18.95, 0.32, 10.5),
    (15, "AIR", 14.61, 7.3, 0.001205, 30423.24, 67500.0),
    (16, "VACUUM", 1e-16, 1e-16, 1e-16, 1e16, 1e16),
)

# Element symbol lookup by atomic number Z (for GSMIXT components)
Z_TO_SYMBOL: dict[int, tuple[str, str]] = {
    1: ("H", "Hydrogen"),
    2: ("He", "Helium"),
    3: ("Li", "Lithium"),
    4: ("Be", "Beryllium"),
    5: ("B", "Boron"),
    6: ("C", "Carbon"),
    7: ("N", "Nitrogen"),
    8: ("O", "Oxygen"),
    9: ("F", "Fluorine"),
    10: ("Ne", "Neon"),
    11: ("Na", "Sodium"),
    12: ("Mg", "Magnesium"),
    13: ("Al", "Aluminum"),
    14: ("Si", "Silicon"),
    15: ("P", "Phosphorus"),
    16: ("S", "Sulfur"),
    17: ("Cl", "Chlorine"),
    18: ("Ar", "Argon"),
    19: ("K", "Potassium"),
    20: ("Ca", "Calcium"),
    22: ("Ti", "Titanium"),
    24: ("Cr", "Chromium"),
    25: ("Mn", "Manganese"),
    26: ("Fe", "Iron"),
    28: ("Ni", "Nickel"),
    29: ("Cu", "Copper"),
    30: ("Zn", "Zinc"),
    35: ("Br", "Bromine"),
    47: ("Ag", "Silver"),
    50: ("Sn", "Tin"),
    54: ("Xe", "Xenon"),
    56: ("Ba", "Barium"),
    73: ("Ta", "Tantalum"),
    74: ("W", "Tungsten"),
    79: ("Au", "Gold"),
    82: ("Pb", "Lead"),
    92: ("U", "Uranium"),
}


def _clean_geant_name(name: str) -> str:
    """Strip GEANT3 trailing '$' terminator and whitespace."""
    if "$" in name:
        name = name.split("$", 1)[0]
    return name.strip()


def _infer_state(name: str, density: float) -> str:
    if density <= 1e-10 or "VACUUM" in name.upper():
        return "vacuum"
    if density < 0.02:
        return "gas"
    if "WATER" in name.upper() or "LIQUID" in name.upper():
        return "liquid"
    return "solid"


@dataclass
class G3Material:
    imat: int
    name: str
    a_eff: float
    z_eff: float
    density_g_cm3: float
    radlen_cm: float | None = None
    intlen_cm: float | None = None
    is_mixture: bool = False
    # For element mixtures: list of (a, z, frac, frac_type)
    components: list[tuple[float, float, float, str]] = field(default_factory=list)
    # For material mixtures (MATE/COMP): list of (child_imat, mass_frac)
    mat_components: list[tuple[int, float]] = field(default_factory=list)


@dataclass
class G3Medium:
    itmed: int
    name: str
    imat: int
    isvol: int
    ifield: int
    fieldm_kg: float
    tmaxfd: float
    stemax: float
    deemax: float
    epsil: float
    stmin: float


@dataclass
class G3Volume:
    name: str
    shape: str
    itmed: int
    par: list[float]
    subsystem: str
    is_sensitive: bool = False
    sensitive_type: str | None = None


@dataclass
class G3Placement:
    child: str
    copy_no: int
    mother: str
    x_cm: float
    y_cm: float
    z_cm: float
    irot: int
    only: str = "ONLY"


def lower_geant3_shape(vol_name: str, shape: str, par: list[float]) -> tuple[str, dict[str, Any]]:
    """Lower a GEANT3 shape + cm/deg parameter array to canonical ``lepacy_db`` (mm/rad)."""
    sh = shape.strip().upper()

    if sh == "BOX":
        dx, dy, dz = par[0], par[1], par[2]
        return "box", {"dx": dx * CM_TO_MM, "dy": dy * CM_TO_MM, "dz": dz * CM_TO_MM}

    if sh == "TUBE":
        rmin, rmax, dz = par[0], par[1], par[2]
        return "tube", {
            "rmin": rmin * CM_TO_MM,
            "rmax": rmax * CM_TO_MM,
            "dz": dz * CM_TO_MM,
            "phi_start": 0.0,
            "phi_delta": 2.0 * math.pi,
        }

    if sh == "TUBS":
        rmin, rmax, dz, phi1, phi2 = par[0], par[1], par[2], par[3], par[4]
        dphi = phi2 - phi1
        if dphi <= 0.0:
            dphi += 360.0
        return "tube", {
            "rmin": rmin * CM_TO_MM,
            "rmax": rmax * CM_TO_MM,
            "dz": dz * CM_TO_MM,
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
        }

    if sh == "CONE":
        dz, rmin1, rmax1, rmin2, rmax2 = par[0], par[1], par[2], par[3], par[4]
        return "cone", {
            "dz": dz * CM_TO_MM,
            "rmin1": rmin1 * CM_TO_MM,
            "rmax1": rmax1 * CM_TO_MM,
            "rmin2": rmin2 * CM_TO_MM,
            "rmax2": rmax2 * CM_TO_MM,
            "phi_start": 0.0,
            "phi_delta": 2.0 * math.pi,
        }

    if sh == "CONS":
        dz, rmin1, rmax1, rmin2, rmax2, phi1, phi2 = par[:7]
        dphi = phi2 - phi1
        if dphi <= 0.0:
            dphi += 360.0
        return "cone", {
            "dz": dz * CM_TO_MM,
            "rmin1": rmin1 * CM_TO_MM,
            "rmax1": rmax1 * CM_TO_MM,
            "rmin2": rmin2 * CM_TO_MM,
            "rmax2": rmax2 * CM_TO_MM,
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
        }

    if sh == "PCON":
        phi1, dphi, nz = par[0], par[1], int(round(par[2]))
        zs: list[float] = []
        rmins: list[float] = []
        rmaxs: list[float] = []
        for k in range(nz):
            zs.append(par[3 + 3 * k] * CM_TO_MM)
            rmins.append(par[4 + 3 * k] * CM_TO_MM)
            rmaxs.append(par[5 + 3 * k] * CM_TO_MM)
        # Ensure strictly non-decreasing z order (reverse if descending)
        if len(zs) >= 2 and zs[0] > zs[-1]:
            zs.reverse()
            rmins.reverse()
            rmaxs.reverse()
        return "polycone", {
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
            "z": zs,
            "rmin": rmins,
            "rmax": rmaxs,
        }

    if sh == "PGON":
        phi1, dphi, nsides, nz = par[0], par[1], int(round(par[2])), int(round(par[3]))
        zs, rmins, rmaxs = [], [], []
        for k in range(nz):
            zs.append(par[4 + 3 * k] * CM_TO_MM)
            rmins.append(par[5 + 3 * k] * CM_TO_MM)
            rmaxs.append(par[6 + 3 * k] * CM_TO_MM)
        if len(zs) >= 2 and zs[0] > zs[-1]:
            zs.reverse()
            rmins.reverse()
            rmaxs.reverse()
        return "polyhedra", {
            "phi_start": phi1 * DEG_TO_RAD,
            "phi_delta": dphi * DEG_TO_RAD,
            "num_sides": nsides,
            "z": zs,
            "rmin": rmins,
            "rmax": rmaxs,
        }

    if sh == "TRD1":
        dx1, dx2, dy, dz = par[0], par[1], par[2], par[3]
        return "trd", {
            "dx1": dx1 * CM_TO_MM,
            "dx2": dx2 * CM_TO_MM,
            "dy1": dy * CM_TO_MM,
            "dy2": dy * CM_TO_MM,
            "dz": dz * CM_TO_MM,
        }

    if sh == "TRD2":
        dx1, dx2, dy1, dy2, dz = par[0], par[1], par[2], par[3], par[4]
        return "trd", {
            "dx1": dx1 * CM_TO_MM,
            "dx2": dx2 * CM_TO_MM,
            "dy1": dy1 * CM_TO_MM,
            "dy2": dy2 * CM_TO_MM,
            "dz": dz * CM_TO_MM,
        }

    if sh == "TRAP":
        dz, theta, phi, h1, bl1, tl1, alp1, h2, bl2, tl2, alp2 = par[:11]
        return "trap", {
            "dz": dz * CM_TO_MM,
            "theta": theta * DEG_TO_RAD,
            "phi": phi * DEG_TO_RAD,
            "h1": h1 * CM_TO_MM,
            "bl1": bl1 * CM_TO_MM,
            "tl1": tl1 * CM_TO_MM,
            "alpha1": alp1 * DEG_TO_RAD,
            "h2": h2 * CM_TO_MM,
            "bl2": bl2 * CM_TO_MM,
            "tl2": tl2 * CM_TO_MM,
            "alpha2": alp2 * DEG_TO_RAD,
        }

    if sh == "PARA":
        # GEANT3 PARA(dx, dy, dz, alpha, theta, phi) is a special case of TRAP
        dx, dy, dz, alpha, theta, phi = par[:6]
        return "trap", {
            "dz": dz * CM_TO_MM,
            "theta": theta * DEG_TO_RAD,
            "phi": phi * DEG_TO_RAD,
            "h1": dy * CM_TO_MM,
            "bl1": dx * CM_TO_MM,
            "tl1": dx * CM_TO_MM,
            "alpha1": alpha * DEG_TO_RAD,
            "h2": dy * CM_TO_MM,
            "bl2": dx * CM_TO_MM,
            "tl2": dx * CM_TO_MM,
            "alpha2": alpha * DEG_TO_RAD,
        }

    raise ValueError(f"Unsupported GEANT3 shape '{shape}' on volume '{vol_name}'")


class Geant3Builder:
    """In-memory virtual GEANT3 state machine matching GALEPH conventions."""

    def __init__(self, field_kg: float = 15.0) -> None:
        self.field_kg = field_kg  # ALEPH ALFIEL = 15.0 kG = 1.5 T
        self.materials: dict[int, G3Material] = {}
        self.media: dict[int, G3Medium] = {}
        self.rotations: dict[int, Transform3D] = {0: Transform3D.identity()}
        self.volumes: dict[str, G3Volume] = {}
        self.placements: list[G3Placement] = []
        self._gsposp_cache: dict[tuple[str, tuple[float, ...]], str] = {}
        self._gsposp_counts: dict[str, int] = {}
        self._sensitive_rules: dict[str, str] = {}

        self.iagmat: int = 0
        self.iagmed: int = 0
        self.iagrot: int = 0

        # Track material name -> imat (using GALEPH's 16-char stripped prefix convention)
        self._mat_by_name16: dict[str, int] = {}
        self._med_by_name: dict[str, int] = {}

    # ------------------------------------------------------------------
    # Materials & Mixtures
    # ------------------------------------------------------------------
    def _register_material(self, mat: G3Material) -> None:
        self.materials[mat.imat] = mat
        if mat.imat > self.iagmat:
            self.iagmat = mat.imat
        key = mat.name[:16].strip()
        # Keep first registration if duplicate name (matches AGGEAN INDEX(ALLNAM, NAME))
        self._mat_by_name16.setdefault(key, mat.imat)

    def find_material(self, name: str) -> int:
        key = _clean_geant_name(name)[:16].strip()
        if key in self._mat_by_name16:
            return self._mat_by_name16[key]
        # Case-insensitive fallback
        low = key.lower()
        for k, imat in self._mat_by_name16.items():
            if k.lower() == low:
                return imat
        raise KeyError(f"GEANT3 material '{name}' (key='{key}') not found")

    def gmate(self) -> None:
        """Populate the 16 standard GEANT3 materials (``CALL GMATE``)."""
        for imat, name, a, z, dens, radl, absl in GMATE_STANDARD:
            self.gsmate(imat, name, a, z, dens, radl, absl)

    def gsmate(
        self,
        imat: int,
        name: str,
        a: float,
        z: float,
        dens: float,
        radl: float = 0.0,
        absl: float = 0.0,
    ) -> int:
        clean = _clean_geant_name(name)
        mat = G3Material(
            imat=imat,
            name=clean,
            a_eff=float(a),
            z_eff=float(z),
            density_g_cm3=float(dens),
            radlen_cm=float(radl) if radl > 0.0 else None,
            intlen_cm=float(absl) if absl > 0.0 else None,
            is_mixture=False,
        )
        self._register_material(mat)
        return imat

    def gsmixt(
        self,
        imat: int,
        name: str,
        aa: list[float],
        zz: list[float],
        dens: float,
        nlmat: int,
        wmat: list[float],
    ) -> int:
        clean = _clean_geant_name(name)
        n = abs(int(nlmat))
        if n == 1:
            # Single-component mixture (e.g. ARGON GAS, XENON GAS, TIN (Sn))
            return self.gsmate(imat, clean, aa[0], zz[0], dens)

        if nlmat < 0:
            # Negative nlmat -> atomic counts; compute mass fractions for a_eff / z_eff
            total_aw = sum(aa[i] * wmat[i] for i in range(n))
            weights = [(aa[i] * wmat[i]) / total_aw for i in range(n)]
            comps = [(float(aa[i]), float(zz[i]), float(wmat[i]), "atom") for i in range(n)]
        else:
            wsum = sum(wmat[:n])
            weights = [wmat[i] / wsum if wsum > 0 else 1.0 / n for i in range(n)]
            comps = [(float(aa[i]), float(zz[i]), float(weights[i]), "mass") for i in range(n)]

        a_eff = sum(aa[i] * weights[i] for i in range(n))
        z_eff = sum(zz[i] * weights[i] for i in range(n))
        mat = G3Material(
            imat=imat,
            name=clean,
            a_eff=a_eff,
            z_eff=z_eff,
            density_g_cm3=float(dens),
            is_mixture=True,
            components=comps,
        )
        self._register_material(mat)
        return imat

    def gsmixt_materials(
        self,
        imat: int,
        name: str,
        child_imats: list[int],
        weights: list[float],
        dens: float,
    ) -> int:
        """Define a mixture composed of existing GEANT3 materials by mass fraction."""
        clean = _clean_geant_name(name)
        wsum = sum(weights)
        norm_w = [w / wsum if wsum > 0 else 1.0 / len(weights) for w in weights]
        a_eff = sum(self.materials[c].a_eff * w for c, w in zip(child_imats, norm_w))
        z_eff = sum(self.materials[c].z_eff * w for c, w in zip(child_imats, norm_w))
        mat = G3Material(
            imat=imat,
            name=clean,
            a_eff=a_eff,
            z_eff=z_eff,
            density_g_cm3=float(dens),
            is_mixture=True,
            mat_components=list(zip(child_imats, norm_w)),
        )
        self._register_material(mat)
        return imat

    def agmix(self, mat_ids: list[int], eps: list[float]) -> tuple[list[float], list[float], list[float], float]:
        """Exact port of ALEPH ``AGMIX``: thickness-weighted density & mass fractions."""
        aa: list[float] = []
        zz: list[float] = []
        ww: list[float] = []
        d_acc = 0.0
        e_acc = 0.0
        for imat, thick in zip(mat_ids, eps):
            m = self.materials[imat]
            aa.append(m.a_eff)
            zz.append(m.z_eff)
            w_i = thick * m.density_g_cm3
            ww.append(w_i)
            d_acc += w_i
            e_acc += thick
        if d_acc > 0.0:
            ww = [w / d_acc for w in ww]
        dens = d_acc / e_acc if e_acc > 0.0 else 0.0
        return aa, zz, ww, dens

    # ------------------------------------------------------------------
    # Tracking Media & Rotations
    # ------------------------------------------------------------------
    def gstmed(
        self,
        itmed: int,
        name: str,
        nmat: int,
        isvol: int = 0,
        ifield: int = 0,
        fieldm: float = 0.0,
        tmaxfd: float = 0.0,
        stemax: float = 0.0,
        deemax: float = 0.0,
        epsil: float = 0.0,
        stmin: float = 0.0,
    ) -> int:
        med = G3Medium(
            itmed=itmed,
            name=_clean_geant_name(name),
            imat=nmat,
            isvol=isvol,
            ifield=ifield,
            fieldm_kg=fieldm,
            tmaxfd=tmaxfd,
            stemax=stemax,
            deemax=deemax,
            epsil=epsil,
            stmin=stmin,
        )
        self.media[itmed] = med
        if itmed > self.iagmed:
            self.iagmed = itmed
        self._med_by_name.setdefault(med.name, itmed)
        return itmed

    def find_medium(self, name: str, default: int = 1) -> int:
        """Port of ALEPH ``AGMEDI(name)``: look up a tracking medium by name."""
        key = _clean_geant_name(name)
        if key in self._med_by_name:
            return self._med_by_name[key]
        low = key.lower()
        for k, itmed in self._med_by_name.items():
            if k.lower() == low:
                return itmed
        return default

    def gsrotm(
        self,
        irot: int,
        theta1: float,
        phi1: float,
        theta2: float,
        phi2: float,
        theta3: float,
        phi3: float,
    ) -> int:
        t = Transform3D.from_geant3_angles(
            theta1_deg=theta1,
            phi1_deg=phi1,
            theta2_deg=theta2,
            phi2_deg=phi2,
            theta3_deg=theta3,
            phi3_deg=phi3,
        )
        self.rotations[irot] = t
        if irot > self.iagrot:
            self.iagrot = irot
        return irot

    # ------------------------------------------------------------------
    # Volumes & Placements
    # ------------------------------------------------------------------
    def gsvolu(self, name: str, shape: str, numed: int, par: list[float], *, subsystem: str) -> str:
        vname = name.strip()
        stype = self._sensitive_rules.get(vname)
        self.volumes[vname] = G3Volume(
            name=vname,
            shape=shape.strip().upper(),
            itmed=int(numed),
            par=[float(x) for x in par],
            subsystem=subsystem,
            is_sensitive=stype is not None,
            sensitive_type=stype,
        )
        return vname

    def gspos(
        self,
        name: str,
        nr: int,
        mother: str,
        x: float,
        y: float,
        z: float,
        irot: int = 0,
        only: str = "ONLY",
    ) -> None:
        self.placements.append(
            G3Placement(
                child=name.strip(),
                copy_no=int(nr),
                mother=mother.strip(),
                x_cm=float(x),
                y_cm=float(y),
                z_cm=float(z),
                irot=int(irot),
                only=only.strip().upper() or "ONLY",
            )
        )

    def gsposp(
        self,
        name: str,
        nr: int,
        mother: str,
        x: float,
        y: float,
        z: float,
        irot: int,
        only: str,
        par: list[float],
    ) -> str:
        """Port of GEANT3 ``GSPOSP``: place a parameterized volume with explicit dimensions.

        Deduplicates identical ``(name, par)`` variants so repeated shapes share one
        ``logical_volume`` template in SQLite/DD4hep.
        """
        base = name.strip()
        if base not in self.volumes:
            raise KeyError(f"GSPOSP: template volume '{base}' not defined via gsvolu()")
        tmpl = self.volumes[base]
        par_f = [float(p) for p in par]
        key = (base, tuple(round(p, 7) for p in par_f))
        if key in self._gsposp_cache:
            vname = self._gsposp_cache[key]
        else:
            idx = self._gsposp_counts.get(base, 0) + 1
            self._gsposp_counts[base] = idx
            vname = f"{base}__p{idx}"
            self.volumes[vname] = G3Volume(
                name=vname,
                shape=tmpl.shape,
                itmed=tmpl.itmed,
                par=par_f,
                subsystem=tmpl.subsystem,
                is_sensitive=tmpl.is_sensitive or (base in self._sensitive_rules),
                sensitive_type=tmpl.sensitive_type or self._sensitive_rules.get(base),
            )
            self._gsposp_cache[key] = vname
        self.gspos(vname, nr, mother, x, y, z, irot, only)
        return vname

    def gsdvn2(
        self,
        name: str,
        mother: str,
        ndiv: int,
        iaxis: int,
        c0_deg: float = 0.0,
        numed: int | None = None,
        *,
        subsystem: str | None = None,
    ) -> str:
        """Port of GEANT3 ``GSDVN2`` / ``GSDVN`` for phi-sector divisions (``iaxis == 2``)."""
        mname = mother.strip()
        if mname not in self.volumes:
            raise KeyError(f"GSDVN2: mother volume '{mname}' not defined")
        if iaxis != 2:
            raise NotImplementedError(f"GSDVN2 currently supports phi divisions (iaxis=2), got {iaxis}")
        mvol = self.volumes[mname]
        med = numed if (numed is not None and numed > 0) else mvol.itmed
        sub = subsystem or mvol.subsystem

        if mvol.shape == "TUBE":
            rmin, rmax, dz = mvol.par[:3]
            step = 360.0 / float(ndiv)
            half = 0.5 * step
            self.gsvolu(name, "TUBS", med, [rmin, rmax, dz, -half, half], subsystem=sub)
        elif mvol.shape == "TUBS":
            rmin, rmax, dz, p1, p2 = mvol.par[:5]
            span = p2 - p1
            if span <= 0.0:
                span += 360.0
            step = span / float(ndiv)
            half = 0.5 * step
            self.gsvolu(name, "TUBS", med, [rmin, rmax, dz, -half, half], subsystem=sub)
        elif mvol.shape == "PCON":
            phi1, dphi = mvol.par[0], mvol.par[1]
            nz = int(round(mvol.par[2]))
            step = dphi / float(ndiv)
            half = 0.5 * step
            new_par = [-half, step, float(nz)] + list(mvol.par[3 : 3 + 3 * nz])
            self.gsvolu(name, "PCON", med, new_par, subsystem=sub)
        else:
            raise NotImplementedError(f"GSDVN2 phi-division not supported for mother shape '{mvol.shape}'")

        for k in range(1, ndiv + 1):
            phi_center = (c0_deg + (k - 0.5) * step) % 360.0
            phi_y = (phi_center + 90.0) % 360.0
            irot = self.gsrotm(self.iagrot + 1, 90.0, phi_center, 90.0, phi_y, 0.0, 0.0)
            self.gspos(name, k, mname, 0.0, 0.0, 0.0, irot, "ONLY")
        return name.strip()

    def gsdvn(self, name: str, mother: str, ndiv: int, iaxis: int, *, subsystem: str | None = None) -> str:
        """Port of GEANT3 ``GSDVN`` (``C0 = 0``, inherit mother medium)."""
        return self.gsdvn2(name, mother, ndiv, iaxis, c0_deg=0.0, numed=None, subsystem=subsystem)

    def mark_sensitive(self, vol_name: str, sensitive_type: str) -> None:
        vname = vol_name.strip()
        self._sensitive_rules[vname] = sensitive_type
        if vname in self.volumes:
            self.volumes[vname].is_sensitive = True
            self.volumes[vname].sensitive_type = sensitive_type
        prefix = f"{vname}__p"
        for k, v in self.volumes.items():
            if k.startswith(prefix):
                v.is_sensitive = True
                v.sensitive_type = sensitive_type

    # ------------------------------------------------------------------
    # Export to canonical LEPacy SQLite
    # ------------------------------------------------------------------
    def export_to_db(
        self,
        db_path: str | Path,
        epoch: Epoch,
        *,
        root_volume: str = "ALEF",
        magnetic_fields: list[MagneticField] | None = None,
    ) -> dict[str, int]:
        """Write the recorded GEANT3 geometry tree into a canonical LEPacy SQLite DB."""
        if root_volume not in self.volumes:
            raise ValueError(f"Root volume '{root_volume}' was not defined via gsvolu()")

        # Determine reachable volumes from root_volume (skip unplaced helper definitions)
        children_by_mother: dict[str, list[G3Placement]] = {}
        for pl in self.placements:
            if pl.child in self.volumes and pl.mother in self.volumes:
                children_by_mother.setdefault(pl.mother, []).append(pl)

        reachable: set[str] = set()
        stack = [root_volume]
        while stack:
            cur = stack.pop()
            if cur in reachable:
                continue
            reachable.add(cur)
            for pl in children_by_mother.get(cur, ()):
                stack.append(pl.child)

        # Used media and transitive closure of materials (sorted by imat = dependency order)
        used_media = {self.volumes[v].itmed for v in reachable}
        used_mats: set[int] = set()
        mstack = [self.media[m].imat for m in used_media if m in self.media]
        while mstack:
            mid = mstack.pop()
            if mid in used_mats or mid not in self.materials:
                continue
            used_mats.add(mid)
            for child_mid, _ in self.materials[mid].mat_components:
                mstack.append(child_mid)

        with LepacyDatabase.create(db_path, overwrite=True) as db:
            epoch_id = db.add_epoch(epoch)

            # 1. Insert materials in imat creation order (children always before parents)
            inserted_elements: set[str] = set()
            mat_name_by_imat: dict[int, str] = {}
            used_mat_names: set[str] = set()

            for imat in sorted(used_mats):
                m = self.materials[imat]
                base = m.name or f"MAT_{imat}"
                unique_name = base
                k = 2
                while unique_name in used_mat_names:
                    unique_name = f"{base}_{k}"
                    k += 1
                used_mat_names.add(unique_name)
                mat_name_by_imat[imat] = unique_name

                comps: list[MaterialComponent] = []
                if m.mat_components:
                    # Aggregate repeated child materials if any
                    cm_map: dict[int, float] = {}
                    for child_mid, w_c in m.mat_components:
                        cm_map[child_mid] = cm_map.get(child_mid, 0.0) + w_c
                    for child_mid, w_c in cm_map.items():
                        comps.append(
                            MaterialComponent(
                                component_type="material",
                                component_name=mat_name_by_imat[child_mid],
                                fraction=w_c,
                                frac_type="mass",
                            )
                        )
                elif m.is_mixture and m.components:
                    el_map: dict[tuple[str, str], float] = {}
                    for a_c, z_c, frac_c, ftype in m.components:
                        z_int = max(1, int(round(z_c)))
                        if z_int in Z_TO_SYMBOL:
                            sym, el_name = Z_TO_SYMBOL[z_int]
                        else:
                            sym, el_name = f"Z{z_int}", f"Element_{z_int}"
                        if sym not in inserted_elements:
                            db.add_element(Element(symbol=sym, name=el_name, z=float(z_int), a=a_c))
                            inserted_elements.add(sym)
                        el_map[(sym, ftype)] = el_map.get((sym, ftype), 0.0) + frac_c
                    for (sym, ftype), frac_c in el_map.items():
                        comps.append(
                            MaterialComponent(
                                component_type="element",
                                component_name=sym,
                                fraction=frac_c,
                                frac_type=ftype,
                            )
                        )

                state = _infer_state(unique_name, m.density_g_cm3)
                is_vac = state == "vacuum"
                db.add_material(
                    epoch_id,
                    Material(
                        name=unique_name,
                        density_g_cm3=1e-25 if is_vac else m.density_g_cm3,
                        z_eff=1.0 if is_vac else (None if comps else m.z_eff),
                        a_eff=1.008 if is_vac else (None if comps else m.a_eff),
                        radlen_mm=m.radlen_cm * CM_TO_MM if (m.radlen_cm and not is_vac) else None,
                        intlen_mm=m.intlen_cm * CM_TO_MM if (m.intlen_cm and not is_vac) else None,
                        state=state,
                        is_mixture=bool(comps),
                        components=comps,
                    ),
                )

            # 2. Insert tracking media
            med_name_by_id: dict[int, str] = {}
            used_med_names: set[str] = set()
            for itmed in sorted(used_media):
                tm = self.media[itmed]
                base = tm.name or f"TMED_{itmed}"
                uname = base
                k = 2
                while uname in used_med_names:
                    uname = f"{base}_{k}"
                    k += 1
                used_med_names.add(uname)
                med_name_by_id[itmed] = uname
                db.add_tracking_medium(
                    epoch_id,
                    TrackingMedium(
                        name=uname,
                        material_name=mat_name_by_imat[tm.imat],
                        is_sensitive=bool(tm.isvol),
                        field_flag=tm.ifield,
                        field_max_t=tm.fieldm_kg * 0.1,  # kG -> T
                        tmaxfd_deg=tm.tmaxfd,
                        stemax_mm=tm.stemax * CM_TO_MM if tm.stemax > 0 else None,
                        deemax=tm.deemax if tm.deemax > 0 else None,
                        epsil_mm=tm.epsil * CM_TO_MM if tm.epsil > 0 else None,
                        stmin_mm=tm.stmin * CM_TO_MM if tm.stmin > 0 else None,
                    ),
                )

            # 3. Insert solids & logical volumes
            for vname in sorted(reachable):
                v = self.volumes[vname]
                shape_type, params = lower_geant3_shape(v.name, v.shape, v.par)
                solid_name = f"{v.name}_solid"
                db.add_solid(
                    epoch_id,
                    Solid(name=solid_name, shape_type=shape_type, params=params, source_shape=v.shape),
                )
                tm = self.media[v.itmed]
                db.add_logical_volume(
                    epoch_id,
                    LogicalVolume(
                        name=v.name,
                        solid_name=solid_name,
                        material_name=mat_name_by_imat[tm.imat],
                        medium_name=med_name_by_id[v.itmed],
                        subsystem=v.subsystem,
                        is_sensitive=v.is_sensitive,
                        sensitive_type=v.sensitive_type,
                        source_path=f"/{v.subsystem}/{v.name}",
                    ),
                )

            # 4. Insert root placement + all reachable daughter placements
            db.add_placement(
                epoch_id,
                Placement(
                    parent_vol_name=None,
                    child_vol_name=root_volume,
                    name=root_volume,
                    copy_no=1,
                    transform=Transform3D.identity(),
                    mode="both",
                    only_flag="ONLY",
                    source_path=f"/{root_volume}",
                ),
            )

            placements_written = 1
            for pl in self.placements:
                if pl.mother not in reachable or pl.child not in reachable:
                    continue
                rot = self.rotations.get(pl.irot, Transform3D.identity())
                tr = Transform3D(
                    tx=pl.x_cm * CM_TO_MM,
                    ty=pl.y_cm * CM_TO_MM,
                    tz=pl.z_cm * CM_TO_MM,
                    r00=rot.r00,
                    r01=rot.r01,
                    r02=rot.r02,
                    r10=rot.r10,
                    r11=rot.r11,
                    r12=rot.r12,
                    r20=rot.r20,
                    r21=rot.r21,
                    r22=rot.r22,
                )
                db.add_placement(
                    epoch_id,
                    Placement(
                        parent_vol_name=pl.mother,
                        child_vol_name=pl.child,
                        name=f"{pl.child}_{pl.copy_no}",
                        copy_no=pl.copy_no,
                        transform=tr,
                        mode="both",
                        only_flag=pl.only,
                        source_path=f"/{pl.mother}/{pl.child}#{pl.copy_no}",
                    ),
                )
                placements_written += 1

            # 5. Magnetic fields
            fields_written = 0
            for mf in magnetic_fields or ():
                db.add_magnetic_field(epoch_id, mf)
                fields_written += 1

        return {
            "materials": len(used_mats),
            "tracking_media": len(used_media),
            "solids": len(reachable),
            "logical_volumes": len(reachable),
            "placements": placements_written,
            "sensitive_volumes": sum(1 for v in reachable if self.volumes[v].is_sensitive),
            "magnetic_fields": fields_written,
        }
