-- =============================================================================
-- LEPacy Canonical Geometry Database Schema (SQLite 3)
-- Schema Version: 0.1.0
--
-- Unified relational geometry/materials/IOV schema for all LEP experiments:
--   - DELPHI (CARGO / DDAPP)
--   - ALEPH  (GALEPH / GEANT3 + ADBSCONS BOS)
--   - OPAL   (GOPAL  / GEANT3 + FZ INIT + RZ)
--   - L3     (SIL3   / GEANT3 + DBL3)
--
-- Canonical Units:
--   - Lengths:        millimeters (mm)
--   - Angles:         radians (rad)
--   - Densities:      g / cm^3
--   - Atomic weights: g / mol
--   - Magnetic field: Tesla (T)
--   - Timestamps:     ISO-8601 UTC strings (e.g. '1998-04-01T00:00:00Z')
--
-- Transform Convention (placements, boolean_ops, alignments):
--   Active local-to-parent rigid transform:
--     x_parent = R * x_child + t
--   where R = [[r00, r01, r02], [r10, r11, r12], [r20, r21, r22]] is
--   orthogonal (R^T * R = I). Reflections (det(R) = -1) are permitted and
--   detectable directly from R.
-- =============================================================================

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- 1. Database-level metadata & provenance
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS metadata (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- -----------------------------------------------------------------------------
-- 2. Epochs / Intervals of Validity (supports both timestamps & run ranges)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS epochs (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment       TEXT NOT NULL CHECK (experiment IN ('aleph', 'delphi', 'l3', 'opal', 'test')),
    tag              TEXT NOT NULL,
    description      TEXT NOT NULL DEFAULT '',
    valid_from       TEXT,              -- ISO-8601 timestamp (DELPHI IOVs, etc.)
    valid_to         TEXT,              -- ISO-8601 timestamp (NULL = open-ended)
    run_min          INTEGER,           -- Inclusive start run (ALEPH/OPAL/L3)
    run_max          INTEGER,           -- Inclusive end run
    setup_codes_json TEXT,              -- Optional JSON map, e.g. ALEPH ADBR {"BP": 4, "VD": 8, ...}
    source_info      TEXT NOT NULL DEFAULT '',
    UNIQUE (experiment, tag)
);

-- -----------------------------------------------------------------------------
-- 3. Elements, Materials, and Mixture Components
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS elements (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL UNIQUE,
    name   TEXT NOT NULL,
    z      REAL NOT NULL CHECK (z > 0.0),
    a      REAL NOT NULL CHECK (a > 0.0)
);

CREATE TABLE IF NOT EXISTS materials (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id      INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    density_g_cm3 REAL NOT NULL CHECK (density_g_cm3 >= 0.0),
    state         TEXT NOT NULL DEFAULT 'unknown'
                  CHECK (state IN ('solid', 'liquid', 'gas', 'vacuum', 'unknown')),
    z_eff         REAL,                 -- Effective Z (DELPHI MATF, GEANT3 GSMATE)
    a_eff         REAL,                 -- Effective A in g/mol
    radlen_mm     REAL,                 -- Radiation length X0 in mm (optional override/reference)
    intlen_mm     REAL,                 -- Nuclear interaction length lambda_I in mm
    is_mixture    INTEGER NOT NULL DEFAULT 0 CHECK (is_mixture IN (0, 1)),
    source_json   TEXT,                 -- Original legacy fields/comments for auditability
    UNIQUE (epoch_id, name)
);

CREATE TABLE IF NOT EXISTS material_components (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id    INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    component_type TEXT NOT NULL CHECK (component_type IN ('element', 'material')),
    component_name TEXT NOT NULL,
    fraction       REAL NOT NULL CHECK (fraction > 0.0),
    frac_type      TEXT NOT NULL CHECK (frac_type IN ('atom', 'mass', 'volume'))
);

-- -----------------------------------------------------------------------------
-- 4. Optional GEANT3 Tracking Media (ALEPH, OPAL, L3; optional for DELPHI)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tracking_media (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id     INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    material_id  INTEGER NOT NULL REFERENCES materials(id) ON DELETE RESTRICT,
    is_sensitive INTEGER NOT NULL DEFAULT 0 CHECK (is_sensitive IN (0, 1)),
    field_flag   INTEGER NOT NULL DEFAULT 0,
    field_max_t  REAL    NOT NULL DEFAULT 0.0,
    tmaxfd_deg   REAL,
    stemax_mm    REAL,
    deemax       REAL,
    epsil_mm     REAL,
    stmin_mm     REAL,
    params_json  TEXT,                  -- Extra GSTPAR cut/process overrides
    source_json  TEXT,
    UNIQUE (epoch_id, name)
);

-- -----------------------------------------------------------------------------
-- 5. Canonical Solids & Recursive Boolean Operations
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS solids (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id     INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    shape_type   TEXT NOT NULL CHECK (shape_type IN (
                     'assembly',
                     'box',
                     'tube',
                     'cone',
                     'polycone',
                     'polyhedra',
                     'trd',
                     'trap',
                     'arb8',
                     'sphere',
                     'paraboloid',
                     'eltube',
                     'hype',
                     'cut_tube',
                     'tessellated',
                     'boolean'
                 )),
    params_json  TEXT NOT NULL,         -- Canonical typed parameters (mm / rad)
    source_shape TEXT,                  -- Original legacy shape code (e.g. CYL1, FORB, TUBS)
    source_json  TEXT,                  -- Original raw parameters for traceability
    UNIQUE (epoch_id, name)
);

CREATE TABLE IF NOT EXISTS boolean_ops (
    solid_id       INTEGER PRIMARY KEY REFERENCES solids(id) ON DELETE CASCADE,
    op             TEXT NOT NULL CHECK (op IN ('union', 'subtraction', 'intersection')),
    left_solid_id  INTEGER NOT NULL REFERENCES solids(id) ON DELETE RESTRICT,
    right_solid_id INTEGER NOT NULL REFERENCES solids(id) ON DELETE RESTRICT,
    tx             REAL NOT NULL DEFAULT 0.0,
    ty             REAL NOT NULL DEFAULT 0.0,
    tz             REAL NOT NULL DEFAULT 0.0,
    r00            REAL NOT NULL DEFAULT 1.0,
    r01            REAL NOT NULL DEFAULT 0.0,
    r02            REAL NOT NULL DEFAULT 0.0,
    r10            REAL NOT NULL DEFAULT 0.0,
    r11            REAL NOT NULL DEFAULT 1.0,
    r12            REAL NOT NULL DEFAULT 0.0,
    r20            REAL NOT NULL DEFAULT 0.0,
    r21            REAL NOT NULL DEFAULT 0.0,
    r22            REAL NOT NULL DEFAULT 1.0
);

-- -----------------------------------------------------------------------------
-- 6. Logical Volumes & Physical Placements (DAG with Template Sharing)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS logical_volumes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id       INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    subsystem      TEXT NOT NULL,       -- Top-level detector code (e.g. BEA*, VD**, TPC*, VDET)
    solid_id       INTEGER NOT NULL REFERENCES solids(id) ON DELETE RESTRICT,
    material_id    INTEGER REFERENCES materials(id) ON DELETE RESTRICT,  -- NULL allowed only for 'assembly'
    medium_id      INTEGER REFERENCES tracking_media(id) ON DELETE SET NULL,
    is_sensitive   INTEGER NOT NULL DEFAULT 0 CHECK (is_sensitive IN (0, 1)),
    sensitive_type TEXT,                -- e.g. 'tracker', 'calorimeter', 'rich', 'muon'
    vis_attrs_json TEXT,                -- Optional color/visibility metadata
    division_json  TEXT,                -- Optional GEANT3 GSDVN/GSDVT regular division descriptor
    source_path    TEXT,                -- Legacy path (e.g. /BEA*/TRA1/TCO1)
    source_json    TEXT,
    UNIQUE (epoch_id, name)
);

CREATE TABLE IF NOT EXISTS placements (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id      INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    parent_vol_id INTEGER REFERENCES logical_volumes(id) ON DELETE CASCADE, -- NULL for root envelope
    child_vol_id  INTEGER NOT NULL REFERENCES logical_volumes(id) ON DELETE RESTRICT,
    name          TEXT NOT NULL,
    copy_no       INTEGER NOT NULL DEFAULT 0,
    tx            REAL NOT NULL DEFAULT 0.0,
    ty            REAL NOT NULL DEFAULT 0.0,
    tz            REAL NOT NULL DEFAULT 0.0,
    r00           REAL NOT NULL DEFAULT 1.0,
    r01           REAL NOT NULL DEFAULT 0.0,
    r02           REAL NOT NULL DEFAULT 0.0,
    r10           REAL NOT NULL DEFAULT 0.0,
    r11           REAL NOT NULL DEFAULT 1.0,
    r12           REAL NOT NULL DEFAULT 0.0,
    r20           REAL NOT NULL DEFAULT 0.0,
    r21           REAL NOT NULL DEFAULT 0.0,
    r22           REAL NOT NULL DEFAULT 1.0,
    only_flag     TEXT NOT NULL DEFAULT 'ONLY' CHECK (only_flag IN ('ONLY', 'MANY')),
    mode          TEXT NOT NULL DEFAULT 'both' CHECK (mode IN ('both', 'raw', 'clean')),
    source_path   TEXT,
    source_json   TEXT
);

-- -----------------------------------------------------------------------------
-- 7. Alignments, Sensing Devices, and Magnetic Fields
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alignments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id    INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    volume_path TEXT NOT NULL,
    dx          REAL NOT NULL DEFAULT 0.0,
    dy          REAL NOT NULL DEFAULT 0.0,
    dz          REAL NOT NULL DEFAULT 0.0,
    r00         REAL NOT NULL DEFAULT 1.0,
    r01         REAL NOT NULL DEFAULT 0.0,
    r02         REAL NOT NULL DEFAULT 0.0,
    r10         REAL NOT NULL DEFAULT 0.0,
    r11         REAL NOT NULL DEFAULT 1.0,
    r12         REAL NOT NULL DEFAULT 0.0,
    r20         REAL NOT NULL DEFAULT 0.0,
    r21         REAL NOT NULL DEFAULT 0.0,
    r22         REAL NOT NULL DEFAULT 1.0,
    valid_from  TEXT,
    valid_to    TEXT,
    run_min     INTEGER,
    run_max     INTEGER,
    source_json TEXT
);

CREATE TABLE IF NOT EXISTS sensing_devices (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id       INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    logical_vol_id INTEGER REFERENCES logical_volumes(id) ON DELETE SET NULL,
    subdetector    TEXT NOT NULL,
    device_type    TEXT NOT NULL,
    n_channels     INTEGER,
    params_json    TEXT NOT NULL,
    source_path    TEXT
);

CREATE TABLE IF NOT EXISTS magnetic_fields (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    epoch_id    INTEGER NOT NULL REFERENCES epochs(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    field_type  TEXT NOT NULL CHECK (field_type IN ('solenoid_uniform', 'map_rz', 'map_3d', 'quadrupole', 'custom')),
    bx          REAL NOT NULL DEFAULT 0.0,
    by          REAL NOT NULL DEFAULT 0.0,
    bz          REAL NOT NULL DEFAULT 0.0,
    r_max_mm    REAL,
    z_min_mm    REAL,
    z_max_mm    REAL,
    map_uri     TEXT,
    params_json TEXT,
    UNIQUE (epoch_id, name)
);

-- -----------------------------------------------------------------------------
-- 8. Indexes for fast DD4hep/Python queries
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_materials_epoch       ON materials(epoch_id);
CREATE INDEX IF NOT EXISTS idx_matcomp_material      ON material_components(material_id);
CREATE INDEX IF NOT EXISTS idx_tmed_epoch            ON tracking_media(epoch_id);
CREATE INDEX IF NOT EXISTS idx_solids_epoch_type     ON solids(epoch_id, shape_type);
CREATE INDEX IF NOT EXISTS idx_lvol_epoch_subsys     ON logical_volumes(epoch_id, subsystem);
CREATE INDEX IF NOT EXISTS idx_place_epoch_parent    ON placements(epoch_id, parent_vol_id);
CREATE INDEX IF NOT EXISTS idx_place_epoch_child     ON placements(epoch_id, child_vol_id);
CREATE INDEX IF NOT EXISTS idx_place_mode            ON placements(epoch_id, mode);
CREATE INDEX IF NOT EXISTS idx_align_epoch_path      ON alignments(epoch_id, volume_path);
CREATE INDEX IF NOT EXISTS idx_sdev_epoch_subdet     ON sensing_devices(epoch_id, subdetector);
