#pragma once

#include <array>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace lepacy {

struct RigidTransform {
  double tx{0.0}, ty{0.0}, tz{0.0};  // mm
  std::array<double, 9> r{1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0};

  bool isIdentity(double pos_tol = 1e-9, double rot_tol = 1e-9) const noexcept;
  bool isPureTranslation(double rot_tol = 1e-9) const noexcept;
  bool isPureRotation(double pos_tol = 1e-9) const noexcept;
};

struct ElementRecord {
  int64_t id{0};
  std::string symbol;
  std::string name;
  double z{0.0};
  double a{0.0};
};

struct MaterialComponentRecord {
  std::string component_type;  // 'element' | 'material'
  std::string component_name;
  double fraction{0.0};
  std::string frac_type;  // 'atom' | 'mass' | 'volume'
};

struct MaterialRecord {
  int64_t id{0};
  std::string name;
  double density_g_cm3{0.0};
  std::string state;
  std::optional<double> z_eff;
  std::optional<double> a_eff;
  std::optional<double> radlen_mm;
  std::optional<double> intlen_mm;
  bool is_mixture{false};
  std::vector<MaterialComponentRecord> components;
};

struct SolidRecord {
  int64_t id{0};
  std::string name;
  std::string shape_type;
  std::string params_json;
  std::string source_shape;
};

struct BooleanOpRecord {
  int64_t solid_id{0};
  std::string op;  // 'union' | 'subtraction' | 'intersection'
  int64_t left_solid_id{0};
  int64_t right_solid_id{0};
  RigidTransform transform;
};

struct LogicalVolumeRecord {
  int64_t id{0};
  std::string name;
  std::string subsystem;
  int64_t solid_id{0};
  std::optional<int64_t> material_id;
  bool is_sensitive{false};
  std::string sensitive_type;
  std::string vis_attrs_json;
  std::string source_path;
};

struct PlacementRecord {
  int64_t id{0};
  std::optional<int64_t> parent_vol_id;
  int64_t child_vol_id{0};
  std::string name;
  int copy_no{0};
  RigidTransform transform;
  std::string only_flag;
  std::string mode;
  std::string source_path;
};

struct MagneticFieldRecord {
  int64_t id{0};
  std::string name;
  std::string field_type;
  double bx{0.0}, by{0.0}, bz{0.0};  // Tesla
  std::optional<double> r_max_mm;
  std::optional<double> z_min_mm;
  std::optional<double> z_max_mm;
  std::string map_uri;
  std::string params_json;
};

struct EpochData {
  int64_t epoch_id{0};
  std::string experiment;
  std::string tag;
  std::string description;

  std::unordered_map<std::string, ElementRecord> elements_by_symbol;
  std::unordered_map<std::string, ElementRecord> elements_by_name;
  std::unordered_map<int64_t, MaterialRecord> materials;
  std::unordered_map<std::string, int64_t> material_id_by_name;
  std::unordered_map<int64_t, SolidRecord> solids;
  std::unordered_map<int64_t, BooleanOpRecord> boolean_ops;
  std::unordered_map<int64_t, LogicalVolumeRecord> logical_volumes;

  // Root placements (parent_vol_id IS NULL) and adjacency parent_lvol_id -> child placements
  std::vector<PlacementRecord> root_placements;
  std::unordered_map<int64_t, std::vector<PlacementRecord>> children_by_parent;
  std::size_t total_placements{0};

  std::vector<MagneticFieldRecord> magnetic_fields;
};

struct LoadOptions {
  std::string db_path;
  std::string experiment;  // optional if tag is unique
  std::string tag;         // optional if DB contains a single epoch
  std::string mode{"clean"};  // 'clean' | 'raw'
  std::unordered_set<std::string> subsystems;          // empty = load all subsystems
  std::unordered_set<std::string> exclude_subsystems;  // optional exclusion list
};

/// Single-pass bulk loader for one epoch of a canonical LEPacy SQLite DB.
EpochData loadEpochFromSQLite(const LoadOptions& opts);

/// Process-local cached loader for the full unfiltered epoch `(db_path, experiment, tag, mode)`.
/// Avoids re-reading SQLite when multiple `<detector>` elements share one DB file.
std::shared_ptr<const EpochData> loadEpochCached(const LoadOptions& opts);

}  // namespace lepacy
