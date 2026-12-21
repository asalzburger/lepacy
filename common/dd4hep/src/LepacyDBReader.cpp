#include "LepacyDBReader.h"

#include <sqlite3.h>

#include <algorithm>
#include <cctype>
#include <cmath>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <utility>

namespace lepacy {

namespace {

struct SQLiteDeleter {
  void operator()(sqlite3* db) const noexcept {
    if (db) sqlite3_close(db);
  }
};

struct StmtDeleter {
  void operator()(sqlite3_stmt* stmt) const noexcept {
    if (stmt) sqlite3_finalize(stmt);
  }
};

using UniqueDB = std::unique_ptr<sqlite3, SQLiteDeleter>;
using UniqueStmt = std::unique_ptr<sqlite3_stmt, StmtDeleter>;

UniqueStmt prepare(sqlite3* db, const char* sql) {
  sqlite3_stmt* raw = nullptr;
  int rc = sqlite3_prepare_v2(db, sql, -1, &raw, nullptr);
  if (rc != SQLITE_OK) {
    throw std::runtime_error(std::string("SQLite prepare failed: ") + sqlite3_errmsg(db) + " | SQL: " + sql);
  }
  return UniqueStmt(raw);
}

std::string colText(sqlite3_stmt* stmt, int col) {
  const unsigned char* txt = sqlite3_column_text(stmt, col);
  return txt ? reinterpret_cast<const char*>(txt) : std::string{};
}

std::optional<double> colOptDouble(sqlite3_stmt* stmt, int col) {
  if (sqlite3_column_type(stmt, col) == SQLITE_NULL) return std::nullopt;
  return sqlite3_column_double(stmt, col);
}

std::optional<int64_t> colOptInt64(sqlite3_stmt* stmt, int col) {
  if (sqlite3_column_type(stmt, col) == SQLITE_NULL) return std::nullopt;
  return sqlite3_column_int64(stmt, col);
}

RigidTransform readTransform(sqlite3_stmt* stmt, int start_col) {
  RigidTransform t;
  t.tx = sqlite3_column_double(stmt, start_col + 0);
  t.ty = sqlite3_column_double(stmt, start_col + 1);
  t.tz = sqlite3_column_double(stmt, start_col + 2);
  for (int i = 0; i < 9; ++i) {
    t.r[i] = sqlite3_column_double(stmt, start_col + 3 + i);
  }
  return t;
}

std::string toUpper(std::string s) {
  for (char& ch : s) {
    ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch)));
  }
  return s;
}

}  // namespace

bool RigidTransform::isIdentity(double pos_tol, double rot_tol) const noexcept {
  return isPureRotation(pos_tol) && isPureTranslation(rot_tol);
}

bool RigidTransform::isPureTranslation(double rot_tol) const noexcept {
  return std::abs(r[0] - 1.0) <= rot_tol && std::abs(r[4] - 1.0) <= rot_tol && std::abs(r[8] - 1.0) <= rot_tol &&
         std::abs(r[1]) <= rot_tol && std::abs(r[2]) <= rot_tol && std::abs(r[3]) <= rot_tol &&
         std::abs(r[5]) <= rot_tol && std::abs(r[6]) <= rot_tol && std::abs(r[7]) <= rot_tol;
}

bool RigidTransform::isPureRotation(double pos_tol) const noexcept {
  return std::abs(tx) <= pos_tol && std::abs(ty) <= pos_tol && std::abs(tz) <= pos_tol;
}

EpochData loadEpochFromSQLite(const LoadOptions& opts) {
  if (opts.db_path.empty()) {
    throw std::runtime_error("LepacyDBReader: db_path must not be empty");
  }
  if (opts.mode != "clean" && opts.mode != "raw") {
    throw std::runtime_error("LepacyDBReader: mode must be 'clean' or 'raw', got '" + opts.mode + "'");
  }

  sqlite3* raw_db = nullptr;
  int rc = sqlite3_open_v2(opts.db_path.c_str(), &raw_db, SQLITE_OPEN_READONLY, nullptr);
  UniqueDB db(raw_db);
  if (rc != SQLITE_OK || !db) {
    throw std::runtime_error("LepacyDBReader: failed to open SQLite DB '" + opts.db_path +
                             "': " + (db ? sqlite3_errmsg(db.get()) : "out of memory"));
  }

  // Read-only performance pragmas (memory-mapped I/O & larger cache)
  sqlite3_exec(db.get(), "PRAGMA query_only = ON;", nullptr, nullptr, nullptr);
  sqlite3_exec(db.get(), "PRAGMA mmap_size = 268435456;", nullptr, nullptr, nullptr);

  EpochData data;

  // 1. Resolve target epoch
  {
    UniqueStmt stmt;
    if (!opts.experiment.empty() && !opts.tag.empty()) {
      stmt = prepare(db.get(), "SELECT id, experiment, tag, description FROM epochs WHERE experiment = ? AND tag = ?");
      sqlite3_bind_text(stmt.get(), 1, opts.experiment.c_str(), -1, SQLITE_TRANSIENT);
      sqlite3_bind_text(stmt.get(), 2, opts.tag.c_str(), -1, SQLITE_TRANSIENT);
    } else if (!opts.tag.empty()) {
      stmt = prepare(db.get(), "SELECT id, experiment, tag, description FROM epochs WHERE tag = ?");
      sqlite3_bind_text(stmt.get(), 1, opts.tag.c_str(), -1, SQLITE_TRANSIENT);
    } else if (!opts.experiment.empty()) {
      stmt = prepare(db.get(),
                     "SELECT id, experiment, tag, description FROM epochs WHERE experiment = ? ORDER BY id DESC LIMIT 1");
      sqlite3_bind_text(stmt.get(), 1, opts.experiment.c_str(), -1, SQLITE_TRANSIENT);
    } else {
      stmt = prepare(db.get(), "SELECT id, experiment, tag, description FROM epochs ORDER BY id DESC");
    }

    int matches = 0;
    while ((rc = sqlite3_step(stmt.get())) == SQLITE_ROW) {
      ++matches;
      if (matches == 1) {
        data.epoch_id = sqlite3_column_int64(stmt.get(), 0);
        data.experiment = colText(stmt.get(), 1);
        data.tag = colText(stmt.get(), 2);
        data.description = colText(stmt.get(), 3);
      }
    }
    if (matches == 0) {
      throw std::runtime_error("LepacyDBReader: no matching epoch found (experiment='" + opts.experiment + "', tag='" +
                               opts.tag + "')");
    }
    if (matches > 1 && (opts.experiment.empty() || opts.tag.empty())) {
      throw std::runtime_error("LepacyDBReader: multiple epochs match; specify explicit experiment and tag");
    }
  }

  // 2. Elements (global periodic table entries)
  {
    auto stmt = prepare(db.get(), "SELECT id, symbol, name, z, a FROM elements");
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      ElementRecord e;
      e.id = sqlite3_column_int64(stmt.get(), 0);
      e.symbol = colText(stmt.get(), 1);
      e.name = colText(stmt.get(), 2);
      e.z = sqlite3_column_double(stmt.get(), 3);
      e.a = sqlite3_column_double(stmt.get(), 4);
      data.elements_by_symbol[e.symbol] = e;
      data.elements_by_name[e.name] = e;
    }
  }

  // 3. Materials + Material Components (2 flat queries, zero N+1)
  {
    auto stmt = prepare(
        db.get(),
        "SELECT id, name, density_g_cm3, state, z_eff, a_eff, radlen_mm, intlen_mm, is_mixture "
        "FROM materials WHERE epoch_id = ?");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      MaterialRecord m;
      m.id = sqlite3_column_int64(stmt.get(), 0);
      m.name = colText(stmt.get(), 1);
      m.density_g_cm3 = sqlite3_column_double(stmt.get(), 2);
      m.state = colText(stmt.get(), 3);
      m.z_eff = colOptDouble(stmt.get(), 4);
      m.a_eff = colOptDouble(stmt.get(), 5);
      m.radlen_mm = colOptDouble(stmt.get(), 6);
      m.intlen_mm = colOptDouble(stmt.get(), 7);
      m.is_mixture = sqlite3_column_int(stmt.get(), 8) != 0;
      data.material_id_by_name[m.name] = m.id;
      data.materials.emplace(m.id, std::move(m));
    }
  }
  {
    auto stmt = prepare(
        db.get(),
        "SELECT mc.material_id, mc.component_type, mc.component_name, mc.fraction, mc.frac_type "
        "FROM material_components mc JOIN materials m ON mc.material_id = m.id "
        "WHERE m.epoch_id = ? ORDER BY mc.id");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      int64_t mid = sqlite3_column_int64(stmt.get(), 0);
      auto it = data.materials.find(mid);
      if (it == data.materials.end()) continue;
      MaterialComponentRecord c;
      c.component_type = colText(stmt.get(), 1);
      c.component_name = colText(stmt.get(), 2);
      c.fraction = sqlite3_column_double(stmt.get(), 3);
      c.frac_type = colText(stmt.get(), 4);
      it->second.components.push_back(std::move(c));
    }
  }

  // 4. Solids + Boolean ops (2 flat queries)
  {
    auto stmt = prepare(
        db.get(),
        "SELECT id, name, shape_type, params_json, source_shape FROM solids WHERE epoch_id = ?");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    data.solids.reserve(8192);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      SolidRecord s;
      s.id = sqlite3_column_int64(stmt.get(), 0);
      s.name = colText(stmt.get(), 1);
      s.shape_type = colText(stmt.get(), 2);
      s.params_json = colText(stmt.get(), 3);
      s.source_shape = colText(stmt.get(), 4);
      data.solids.emplace(s.id, std::move(s));
    }
  }
  {
    auto stmt = prepare(
        db.get(),
        "SELECT b.solid_id, b.op, b.left_solid_id, b.right_solid_id, "
        "b.tx, b.ty, b.tz, b.r00, b.r01, b.r02, b.r10, b.r11, b.r12, b.r20, b.r21, b.r22 "
        "FROM boolean_ops b JOIN solids s ON b.solid_id = s.id WHERE s.epoch_id = ?");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      BooleanOpRecord b;
      b.solid_id = sqlite3_column_int64(stmt.get(), 0);
      b.op = colText(stmt.get(), 1);
      b.left_solid_id = sqlite3_column_int64(stmt.get(), 2);
      b.right_solid_id = sqlite3_column_int64(stmt.get(), 3);
      b.transform = readTransform(stmt.get(), 4);
      data.boolean_ops.emplace(b.solid_id, std::move(b));
    }
  }

  // 5. Logical Volumes
  {
    auto stmt = prepare(
        db.get(),
        "SELECT id, name, subsystem, solid_id, material_id, is_sensitive, sensitive_type, "
        "vis_attrs_json, source_path FROM logical_volumes WHERE epoch_id = ?");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    data.logical_volumes.reserve(8192);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      LogicalVolumeRecord lv;
      lv.id = sqlite3_column_int64(stmt.get(), 0);
      lv.name = colText(stmt.get(), 1);
      lv.subsystem = colText(stmt.get(), 2);
      lv.solid_id = sqlite3_column_int64(stmt.get(), 3);
      lv.material_id = colOptInt64(stmt.get(), 4);
      lv.is_sensitive = sqlite3_column_int(stmt.get(), 5) != 0;
      lv.sensitive_type = colText(stmt.get(), 6);
      lv.vis_attrs_json = colText(stmt.get(), 7);
      lv.source_path = colText(stmt.get(), 8);
      data.logical_volumes.emplace(lv.id, std::move(lv));
    }
  }

  // 6. Placements (mode IN ('both', opts.mode)), optional subsystem include/exclude filtering on root daughters
  std::unordered_set<std::string> sub_filter;
  for (const auto& s : opts.subsystems) {
    if (!s.empty()) sub_filter.insert(toUpper(s));
  }
  std::unordered_set<std::string> excl_filter;
  for (const auto& s : opts.exclude_subsystems) {
    if (!s.empty()) excl_filter.insert(toUpper(s));
  }
  {
    auto stmt = prepare(
        db.get(),
        "SELECT id, parent_vol_id, child_vol_id, name, copy_no, "
        "tx, ty, tz, r00, r01, r02, r10, r11, r12, r20, r21, r22, "
        "only_flag, mode, source_path "
        "FROM placements WHERE epoch_id = ? AND mode IN ('both', ?) "
        "ORDER BY COALESCE(parent_vol_id, -1), id");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    sqlite3_bind_text(stmt.get(), 2, opts.mode.c_str(), -1, SQLITE_TRANSIENT);

    std::vector<PlacementRecord> all_non_roots;
    all_non_roots.reserve(8192);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      PlacementRecord p;
      p.id = sqlite3_column_int64(stmt.get(), 0);
      p.parent_vol_id = colOptInt64(stmt.get(), 1);
      p.child_vol_id = sqlite3_column_int64(stmt.get(), 2);
      p.name = colText(stmt.get(), 3);
      p.copy_no = sqlite3_column_int(stmt.get(), 4);
      p.transform = readTransform(stmt.get(), 5);
      p.only_flag = colText(stmt.get(), 17);
      p.mode = colText(stmt.get(), 18);
      p.source_path = colText(stmt.get(), 19);

      if (!p.parent_vol_id.has_value()) {
        data.root_placements.push_back(std::move(p));
      } else {
        all_non_roots.push_back(std::move(p));
      }
    }

    // Track root lvol IDs so subsystem filtering cleanly filters top-level modules under root
    std::unordered_set<int64_t> root_lvol_ids;
    for (const auto& rp : data.root_placements) {
      root_lvol_ids.insert(rp.child_vol_id);
    }

    data.total_placements = data.root_placements.size();
    for (auto& p : all_non_roots) {
      if ((!sub_filter.empty() || !excl_filter.empty()) && root_lvol_ids.count(*p.parent_vol_id) > 0) {
        auto it = data.logical_volumes.find(p.child_vol_id);
        if (it != data.logical_volumes.end()) {
          std::string up = toUpper(it->second.subsystem);
          if (!sub_filter.empty() && sub_filter.count(up) == 0) continue;
          if (!excl_filter.empty() && excl_filter.count(up) > 0) continue;
        }
      }
      data.children_by_parent[*p.parent_vol_id].push_back(std::move(p));
      ++data.total_placements;
    }
  }

  // 7. Magnetic fields
  {
    auto stmt = prepare(
        db.get(),
        "SELECT id, name, field_type, bx, by, bz, r_max_mm, z_min_mm, z_max_mm, map_uri, params_json "
        "FROM magnetic_fields WHERE epoch_id = ? ORDER BY id");
    sqlite3_bind_int64(stmt.get(), 1, data.epoch_id);
    while (sqlite3_step(stmt.get()) == SQLITE_ROW) {
      MagneticFieldRecord f;
      f.id = sqlite3_column_int64(stmt.get(), 0);
      f.name = colText(stmt.get(), 1);
      f.field_type = colText(stmt.get(), 2);
      f.bx = sqlite3_column_double(stmt.get(), 3);
      f.by = sqlite3_column_double(stmt.get(), 4);
      f.bz = sqlite3_column_double(stmt.get(), 5);
      f.r_max_mm = colOptDouble(stmt.get(), 6);
      f.z_min_mm = colOptDouble(stmt.get(), 7);
      f.z_max_mm = colOptDouble(stmt.get(), 8);
      f.map_uri = colText(stmt.get(), 9);
      f.params_json = colText(stmt.get(), 10);
      data.magnetic_fields.push_back(std::move(f));
    }
  }

  return data;
}

std::shared_ptr<const EpochData> loadEpochCached(const LoadOptions& opts) {
  static std::mutex cache_mutex;
  static std::unordered_map<std::string, std::shared_ptr<const EpochData>> cache;

  std::string key = opts.db_path + "|" + opts.experiment + "|" + opts.tag + "|" + opts.mode;
  {
    std::lock_guard<std::mutex> lock(cache_mutex);
    auto it = cache.find(key);
    if (it != cache.end()) return it->second;
  }

  LoadOptions full_opts;
  full_opts.db_path = opts.db_path;
  full_opts.experiment = opts.experiment;
  full_opts.tag = opts.tag;
  full_opts.mode = opts.mode;
  auto loaded = std::make_shared<EpochData>(loadEpochFromSQLite(full_opts));

  std::lock_guard<std::mutex> lock(cache_mutex);
  auto [it, inserted] = cache.emplace(std::move(key), loaded);
  return it->second;
}

}  // namespace lepacy
