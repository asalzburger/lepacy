"""LEPacy canonical SQLite geometry database package."""

from .database import LepacyDatabase
from .models import (
    SCHEMA_VERSION,
    Alignment,
    BooleanOp,
    Element,
    Epoch,
    LogicalVolume,
    MagneticField,
    Material,
    MaterialComponent,
    Placement,
    SensingDevice,
    Solid,
    TrackingMedium,
    Transform3D,
)
from .shapes import CANONICAL_SHAPES, validate_shape_params
from .validate import ValidationReport, validate_database

__all__ = [
    "SCHEMA_VERSION",
    "CANONICAL_SHAPES",
    "Transform3D",
    "Epoch",
    "Element",
    "Material",
    "MaterialComponent",
    "TrackingMedium",
    "Solid",
    "BooleanOp",
    "LogicalVolume",
    "Placement",
    "Alignment",
    "SensingDevice",
    "MagneticField",
    "LepacyDatabase",
    "ValidationReport",
    "validate_shape_params",
    "validate_database",
]
