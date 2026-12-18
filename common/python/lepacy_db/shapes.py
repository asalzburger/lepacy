"""Canonical shape parameter specifications and validators (mm / rad)."""

from __future__ import annotations

import math
from typing import Any

CANONICAL_SHAPES: tuple[str, ...] = (
    "assembly",
    "box",
    "tube",
    "cone",
    "polycone",
    "polyhedra",
    "trd",
    "trap",
    "arb8",
    "sphere",
    "paraboloid",
    "eltube",
    "hype",
    "cut_tube",
    "tessellated",
    "boolean",
)


def _is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _require_keys(params: dict[str, Any], keys: tuple[str, ...], errors: list[str], shape: str) -> bool:
    ok = True
    for k in keys:
        if k not in params:
            errors.append(f"{shape}: missing required parameter '{k}'")
            ok = False
    return ok


def _require_positive(params: dict[str, Any], keys: tuple[str, ...], errors: list[str], shape: str) -> None:
    for k in keys:
        v = params.get(k)
        if not _is_num(v) or v <= 0.0:
            errors.append(f"{shape}: '{k}' must be > 0 (got {v!r})")


def _require_nonneg(params: dict[str, Any], keys: tuple[str, ...], errors: list[str], shape: str) -> None:
    for k in keys:
        v = params.get(k)
        if not _is_num(v) or v < 0.0:
            errors.append(f"{shape}: '{k}' must be >= 0 (got {v!r})")


def _require_numbers(params: dict[str, Any], keys: tuple[str, ...], errors: list[str], shape: str) -> None:
    for k in keys:
        v = params.get(k)
        if not _is_num(v):
            errors.append(f"{shape}: '{k}' must be a finite number (got {v!r})")


def _validate_z_planes(params: dict[str, Any], errors: list[str], shape: str) -> None:
    z = params.get("z")
    rmin = params.get("rmin")
    rmax = params.get("rmax")
    if not (isinstance(z, list) and isinstance(rmin, list) and isinstance(rmax, list)):
        errors.append(f"{shape}: 'z', 'rmin', 'rmax' must be lists")
        return
    if len(z) < 2:
        errors.append(f"{shape}: requires at least 2 z-planes (got {len(z)})")
    if not (len(z) == len(rmin) == len(rmax)):
        errors.append(f"{shape}: 'z', 'rmin', 'rmax' lengths must match ({len(z)}, {len(rmin)}, {len(rmax)})")
        return
    for idx, (zv, r0, r1) in enumerate(zip(z, rmin, rmax)):
        if not (_is_num(zv) and _is_num(r0) and _is_num(r1)):
            errors.append(f"{shape}: plane {idx} has non-numeric values")
            continue
        if r0 < 0.0 or r1 < r0:
            errors.append(f"{shape}: plane {idx} invalid radii rmin={r0}, rmax={r1}")


def validate_shape_params(shape_type: str, params: dict[str, Any]) -> list[str]:
    """Validate canonical shape parameters. Returns a list of error messages (empty = valid)."""
    errors: list[str] = []
    if shape_type not in CANONICAL_SHAPES:
        return [f"Unknown shape_type '{shape_type}'"]
    if not isinstance(params, dict):
        return [f"{shape_type}: params must be a JSON object"]

    if shape_type in ("assembly", "boolean"):
        return errors

    if shape_type == "box":
        if _require_keys(params, ("dx", "dy", "dz"), errors, shape_type):
            _require_positive(params, ("dx", "dy", "dz"), errors, shape_type)

    elif shape_type == "tube":
        if _require_keys(params, ("rmin", "rmax", "dz"), errors, shape_type):
            _require_nonneg(params, ("rmin",), errors, shape_type)
            _require_positive(params, ("rmax", "dz"), errors, shape_type)
            if _is_num(params["rmin"]) and _is_num(params["rmax"]) and params["rmin"] >= params["rmax"]:
                errors.append(f"tube: rmin ({params['rmin']}) must be < rmax ({params['rmax']})")
        if "phi_start" in params:
            _require_numbers(params, ("phi_start",), errors, shape_type)
        if "phi_delta" in params:
            _require_positive(params, ("phi_delta",), errors, shape_type)

    elif shape_type == "cone":
        req = ("dz", "rmin1", "rmax1", "rmin2", "rmax2")
        if _require_keys(params, req, errors, shape_type):
            _require_positive(params, ("dz",), errors, shape_type)
            _require_nonneg(params, ("rmin1", "rmax1", "rmin2", "rmax2"), errors, shape_type)
            if _is_num(params["rmax1"]) and _is_num(params["rmax2"]) and (params["rmax1"] <= 0 and params["rmax2"] <= 0):
                errors.append("cone: at least one of rmax1, rmax2 must be > 0")
            if _is_num(params["rmin1"]) and _is_num(params["rmax1"]) and params["rmin1"] > params["rmax1"]:
                errors.append("cone: rmin1 must be <= rmax1")
            if _is_num(params["rmin2"]) and _is_num(params["rmax2"]) and params["rmin2"] > params["rmax2"]:
                errors.append("cone: rmin2 must be <= rmax2")
        if "phi_start" in params:
            _require_numbers(params, ("phi_start",), errors, shape_type)
        if "phi_delta" in params:
            _require_positive(params, ("phi_delta",), errors, shape_type)

    elif shape_type == "polycone":
        if _require_keys(params, ("phi_start", "phi_delta", "z", "rmin", "rmax"), errors, shape_type):
            _require_numbers(params, ("phi_start",), errors, shape_type)
            _require_positive(params, ("phi_delta",), errors, shape_type)
            _validate_z_planes(params, errors, shape_type)

    elif shape_type == "polyhedra":
        if _require_keys(params, ("phi_start", "phi_delta", "num_sides", "z", "rmin", "rmax"), errors, shape_type):
            _require_numbers(params, ("phi_start",), errors, shape_type)
            _require_positive(params, ("phi_delta",), errors, shape_type)
            ns = params.get("num_sides")
            if not isinstance(ns, int) or isinstance(ns, bool) or ns < 1:
                errors.append(f"polyhedra: 'num_sides' must be an integer >= 1 (got {ns!r})")
            _validate_z_planes(params, errors, shape_type)

    elif shape_type == "trd":
        if _require_keys(params, ("dx1", "dx2", "dy1", "dy2", "dz"), errors, shape_type):
            _require_nonneg(params, ("dx1", "dx2", "dy1", "dy2"), errors, shape_type)
            _require_positive(params, ("dz",), errors, shape_type)

    elif shape_type == "trap":
        req = ("dz", "theta", "phi", "h1", "bl1", "tl1", "alpha1", "h2", "bl2", "tl2", "alpha2")
        if _require_keys(params, req, errors, shape_type):
            _require_positive(params, ("dz",), errors, shape_type)
            _require_nonneg(params, ("h1", "bl1", "tl1", "h2", "bl2", "tl2"), errors, shape_type)
            _require_numbers(params, ("theta", "phi", "alpha1", "alpha2"), errors, shape_type)

    elif shape_type == "arb8":
        if _require_keys(params, ("dz", "vertices"), errors, shape_type):
            _require_positive(params, ("dz",), errors, shape_type)
            verts = params.get("vertices")
            if not isinstance(verts, list) or len(verts) != 8:
                errors.append(f"arb8: 'vertices' must be a list of 8 [x, y] pairs (got {type(verts).__name__})")
            else:
                for idx, v in enumerate(verts):
                    if not (isinstance(v, list) and len(v) == 2 and _is_num(v[0]) and _is_num(v[1])):
                        errors.append(f"arb8: vertex {idx} must be [x, y] numbers")

    elif shape_type == "sphere":
        req = ("rmin", "rmax", "theta_start", "theta_delta", "phi_start", "phi_delta")
        if _require_keys(params, req, errors, shape_type):
            _require_nonneg(params, ("rmin", "theta_start"), errors, shape_type)
            _require_positive(params, ("rmax", "theta_delta", "phi_delta"), errors, shape_type)
            _require_numbers(params, ("phi_start",), errors, shape_type)
            if _is_num(params["rmin"]) and _is_num(params["rmax"]) and params["rmin"] >= params["rmax"]:
                errors.append("sphere: rmin must be < rmax")

    elif shape_type == "paraboloid":
        if _require_keys(params, ("rlo", "rhi", "dz"), errors, shape_type):
            _require_nonneg(params, ("rlo", "rhi"), errors, shape_type)
            _require_positive(params, ("dz",), errors, shape_type)

    elif shape_type == "eltube":
        if _require_keys(params, ("dx", "dy", "dz"), errors, shape_type):
            _require_positive(params, ("dx", "dy", "dz"), errors, shape_type)

    elif shape_type == "hype":
        if _require_keys(params, ("rmin", "rmax", "stereo_in", "stereo_out", "dz"), errors, shape_type):
            _require_nonneg(params, ("rmin",), errors, shape_type)
            _require_positive(params, ("rmax", "dz"), errors, shape_type)
            _require_numbers(params, ("stereo_in", "stereo_out"), errors, shape_type)

    elif shape_type == "cut_tube":
        req = ("rmin", "rmax", "dz", "phi_start", "phi_delta", "n_low", "n_high")
        if _require_keys(params, req, errors, shape_type):
            _require_nonneg(params, ("rmin",), errors, shape_type)
            _require_positive(params, ("rmax", "dz", "phi_delta"), errors, shape_type)
            _require_numbers(params, ("phi_start",), errors, shape_type)
            for nk in ("n_low", "n_high"):
                nv = params.get(nk)
                if not (isinstance(nv, list) and len(nv) == 3 and all(_is_num(c) for c in nv)):
                    errors.append(f"cut_tube: '{nk}' must be a 3-vector of numbers")

    elif shape_type == "tessellated":
        if _require_keys(params, ("vertices", "facets"), errors, shape_type):
            verts = params.get("vertices")
            facets = params.get("facets")
            if not isinstance(verts, list) or len(verts) < 4:
                errors.append("tessellated: 'vertices' must be a list of >= 4 [x, y, z] points")
            else:
                for idx, v in enumerate(verts):
                    if not (isinstance(v, list) and len(v) == 3 and all(_is_num(c) for c in v)):
                        errors.append(f"tessellated: vertex {idx} must be [x, y, z] numbers")
            if not isinstance(facets, list) or len(facets) < 4:
                errors.append("tessellated: 'facets' must be a list of >= 4 index lists")
            elif isinstance(verts, list):
                n_v = len(verts)
                for fidx, facet in enumerate(facets):
                    if not (isinstance(facet, list) and len(facet) in (3, 4)):
                        errors.append(f"tessellated: facet {fidx} must have 3 or 4 vertex indices")
                    elif not all(isinstance(vi, int) and not isinstance(vi, bool) and 0 <= vi < n_v for vi in facet):
                        errors.append(f"tessellated: facet {fidx} has out-of-range vertex index")

    return errors
