#pragma once

#include "LepacyDBReader.h"

#include <DD4hep/DetElement.h>
#include <DD4hep/Detector.h>
#include <DD4hep/Volumes.h>

#include <cstddef>
#include <string>

namespace lepacy {

struct BuildOptions {
  bool deduplicate_solids{true};
  bool deduplicate_volumes{true};
  bool load_fields{true};
  bool create_subsystem_vis{true};
  bool verbose{false};
};

struct BuildStats {
  std::size_t db_materials{0};
  std::size_t created_materials{0};

  std::size_t db_solids{0};
  std::size_t unique_solids{0};
  std::size_t reused_solids{0};

  std::size_t db_logical_volumes{0};
  std::size_t unique_volumes{0};
  std::size_t reused_volumes{0};
  std::size_t empty_assemblies_skipped{0};

  std::size_t total_placements{0};
  std::size_t identity_placements{0};
  std::size_t translation_placements{0};
  std::size_t rotation_placements{0};
  std::size_t general_placements{0};

  std::size_t magnetic_fields_added{0};

  double load_time_ms{0.0};
  double build_time_ms{0.0};
};

/// Build DD4hep materials, deduplicated solids/volumes, placements, and magnetic
/// fields from an already-loaded `EpochData` into `description`.
///
/// Returns the root `DetElement` (named `det_name`, ID `det_id`) placed in
/// `description.worldVolume()`.
dd4hep::DetElement buildGeometry(dd4hep::Detector& description,
                                 const EpochData& data,
                                 const std::string& det_name,
                                 int det_id,
                                 const BuildOptions& opts = {},
                                 BuildStats* out_stats = nullptr);

/// Convenience wrapper: load SQLite epoch and build directly into `description`.
dd4hep::DetElement buildGeometryFromSQLite(dd4hep::Detector& description,
                                           const LoadOptions& load_opts,
                                           const std::string& det_name,
                                           int det_id,
                                           const BuildOptions& build_opts = {},
                                           BuildStats* out_stats = nullptr);

}  // namespace lepacy
