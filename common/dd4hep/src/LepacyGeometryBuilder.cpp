#include "LepacyGeometryBuilder.h"

#include <DD4hep/DD4hepUnits.h>
#include <DD4hep/FieldTypes.h>
#include <DD4hep/Fields.h>
#include <DD4hep/Printout.h>
#include <DD4hep/Shapes.h>

#include <TGeoBBox.h>
#include <TGeoElement.h>
#include <TGeoManager.h>
#include <TGeoMaterial.h>
#include <TGeoMedium.h>

#include <nlohmann/json.hpp>

#include <algorithm>
#include <array>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace lepacy {

namespace {

using json = nlohmann::json;

constexpr std::array<const char*, 10> kDepthFieldNames = {
    "d1", "d2", "d3", "d4", "d5", "d6", "d7", "d8", "d9", "d10"};

std::string toUpper(std::string s) {
  for (char& ch : s) {
    ch = static_cast<char>(std::toupper(static_cast<unsigned char>(ch)));
  }
  return s;
}

/// Sanitize a name for TGeo / DD4hep (safe inside TGeoCompositeShape formulas).
std::string sanitizeName(const std::string& raw) {
  std::string out;
  out.reserve(raw.size() + 4);
  for (char ch : raw) {
    unsigned char u = static_cast<unsigned char>(ch);
    if (std::isalnum(u) || ch == '_') {
      out.push_back(ch);
    } else if (ch == '*') {
      out.push_back('S');
    } else if (ch == '-') {
      out.push_back('M');
    } else {
      out.push_back('_');
    }
  }
  if (out.empty()) out = "V";
  if (std::isdigit(static_cast<unsigned char>(out[0]))) {
    out.insert(out.begin(), 'V');
  }
  return out;
}

/// Group symmetric numbered subsystems (e.g. EMF1/EMF2 -> EMF, LUM1..4 -> LUM)
/// so identical modules across endcaps share both VisAttr and deduplicated Volumes.
std::string subsystemFamily(const std::string& sub) {
  std::string f = sub;
  while (!f.empty() && (std::isdigit(static_cast<unsigned char>(f.back())) || f.back() == '*')) {
    f.pop_back();
  }
  return f.empty() ? sub : f;
}

RigidTransform composeRigid(const RigidTransform& a, const RigidTransform& b) noexcept {
  if (a.isIdentity()) return b;
  if (b.isIdentity()) return a;
  RigidTransform out;
  for (int i = 0; i < 3; ++i) {
    for (int j = 0; j < 3; ++j) {
      out.r[3 * i + j] =
          a.r[3 * i + 0] * b.r[0 + j] + a.r[3 * i + 1] * b.r[3 + j] + a.r[3 * i + 2] * b.r[6 + j];
    }
  }
  out.tx = a.r[0] * b.tx + a.r[1] * b.ty + a.r[2] * b.tz + a.tx;
  out.ty = a.r[3] * b.tx + a.r[4] * b.ty + a.r[5] * b.tz + a.ty;
  out.tz = a.r[6] * b.tx + a.r[7] * b.ty + a.r[8] * b.tz + a.tz;
  return out;
}

/// Apply left Z-reflection S_z = diag(1, 1, -1) to a rigid transform: S_z * (R, t).
RigidTransform leftReflectZ(const RigidTransform& t) noexcept {
  RigidTransform out = t;
  out.r[6] = -out.r[6];
  out.r[7] = -out.r[7];
  out.r[8] = -out.r[8];
  out.tz = -out.tz;
  return out;
}

/// Factor any orthogonal transform M into M = R_proper * S_z^reflected with det(R_proper) = +1.
/// Eliminates det = -1 matrices before ROOT/Geant4 so DD4hep's Geant4VolumeManager never loses
/// reflected volume paths inside TGeoVolumeAssemblies (e.g. OPAL -z endcaps via ROTM#2).
bool factorReflection(const RigidTransform& t, RigidTransform& out_proper) noexcept {
  const double det = t.r[0] * (t.r[4] * t.r[8] - t.r[5] * t.r[7]) -
                     t.r[1] * (t.r[3] * t.r[8] - t.r[5] * t.r[6]) +
                     t.r[2] * (t.r[3] * t.r[7] - t.r[4] * t.r[6]);
  out_proper = t;
  if (det >= 0.0) {
    return false;
  }
  // Multiply on the right by S_z = diag(1, 1, -1): negate column 2 so det(out_proper) = +1.
  out_proper.r[2] = -out_proper.r[2];
  out_proper.r[5] = -out_proper.r[5];
  out_proper.r[8] = -out_proper.r[8];
  return true;
}

/// Quantized transform signature for exact structural deduplication (0.1 um / 1e-7 rot).
std::string transformKey(const RigidTransform& t) {
  if (t.isIdentity()) return "I";
  std::ostringstream os;
  os << std::llround(t.tx * 1e4) << ',' << std::llround(t.ty * 1e4) << ',' << std::llround(t.tz * 1e4);
  if (!t.isPureTranslation()) {
    for (double v : t.r) {
      os << ',' << std::llround(v * 1e7);
    }
  }
  return os.str();
}

dd4hep::Rotation3D toDD4hepRotation(const RigidTransform& t) {
  return dd4hep::Rotation3D(t.r[0], t.r[1], t.r[2], t.r[3], t.r[4], t.r[5], t.r[6], t.r[7], t.r[8]);
}

dd4hep::Transform3D toDD4hepTransform(const RigidTransform& t) {
  return dd4hep::Transform3D(
      toDD4hepRotation(t),
      dd4hep::Translation3D(t.tx * dd4hep::mm, t.ty * dd4hep::mm, t.tz * dd4hep::mm));
}

dd4hep::PlacedVolume placeFast(dd4hep::Volume& parent,
                               const dd4hep::Volume& child,
                               int copy_no,
                               const RigidTransform& t,
                               BuildStats& stats) {
  ++stats.total_placements;
  if (t.isIdentity()) {
    ++stats.identity_placements;
    return parent.placeVolume(child, copy_no);
  }
  if (t.isPureTranslation()) {
    ++stats.translation_placements;
    return parent.placeVolume(
        child, copy_no, dd4hep::Position(t.tx * dd4hep::mm, t.ty * dd4hep::mm, t.tz * dd4hep::mm));
  }
  if (t.isPureRotation()) {
    ++stats.rotation_placements;
    return parent.placeVolume(child, copy_no, toDD4hepRotation(t));
  }
  ++stats.general_placements;
  return parent.placeVolume(child, copy_no, toDD4hepTransform(t));
}

TGeoMaterial::EGeoMaterialState toTGeoState(const std::string& state) {
  if (state == "solid") return TGeoMaterial::kMatStateSolid;
  if (state == "liquid") return TGeoMaterial::kMatStateLiquid;
  if (state == "gas") return TGeoMaterial::kMatStateGas;
  return TGeoMaterial::kMatStateUndefined;
}

/// Return true if a daughter volume's transformed bounding box is completely
/// disjoint from the mother solid's bounding box (which triggers a fatal
/// Geant4 `GeomMgt0002` exception during `G4SmartVoxelHeader::BuildNodes`).
bool isDaughterBBoxDisjoint(const dd4hep::Solid& mother_solid,
                            const dd4hep::Volume& child_vol,
                            const RigidTransform& t,
                            double tol_cm = 1e-3) {
  const auto* mbox = dynamic_cast<const TGeoBBox*>(mother_solid.ptr());
  if (!mbox) return false;
  TGeoShape* cshape = child_vol->GetShape();
  if (!cshape || cshape->IsAssembly()) return false;
  const auto* cbox = dynamic_cast<const TGeoBBox*>(cshape);
  if (!cbox) return false;

  const double* mo = mbox->GetOrigin();
  const double mmin[3] = {mo[0] - mbox->GetDX(), mo[1] - mbox->GetDY(), mo[2] - mbox->GetDZ()};
  const double mmax[3] = {mo[0] + mbox->GetDX(), mo[1] + mbox->GetDY(), mo[2] + mbox->GetDZ()};

  const double* co = cbox->GetOrigin();
  const double cd[3] = {cbox->GetDX(), cbox->GetDY(), cbox->GetDZ()};
  const double tx_cm = t.tx * dd4hep::mm;
  const double ty_cm = t.ty * dd4hep::mm;
  const double tz_cm = t.tz * dd4hep::mm;

  double dmin[3] = {1e30, 1e30, 1e30};
  double dmax[3] = {-1e30, -1e30, -1e30};
  for (int sx : {-1, 1}) {
    for (int sy : {-1, 1}) {
      for (int sz : {-1, 1}) {
        const double lx = co[0] + sx * cd[0];
        const double ly = co[1] + sy * cd[1];
        const double lz = co[2] + sz * cd[2];
        const double mx = t.r[0] * lx + t.r[1] * ly + t.r[2] * lz + tx_cm;
        const double my = t.r[3] * lx + t.r[4] * ly + t.r[5] * lz + ty_cm;
        const double mz = t.r[6] * lx + t.r[7] * ly + t.r[8] * lz + tz_cm;
        const double m[3] = {mx, my, mz};
        for (int k = 0; k < 3; ++k) {
          if (m[k] < dmin[k]) dmin[k] = m[k];
          if (m[k] > dmax[k]) dmax[k] = m[k];
        }
      }
    }
  }
  for (int k = 0; k < 3; ++k) {
    if (dmax[k] < mmin[k] - tol_cm || dmin[k] > mmax[k] + tol_cm) {
      return true;
    }
  }
  return false;
}

class BuilderContext {
 public:
  BuilderContext(dd4hep::Detector& desc,
                 const EpochData& data,
                 const BuildOptions& opts,
                 BuildStats& stats)
      : desc_(desc), data_(data), opts_(opts), stats_(stats), sens_(opts.sens) {
    stats_.db_materials = data_.materials.size();
    stats_.db_solids = data_.solids.size();
    stats_.db_logical_volumes = data_.logical_volumes.size();

    material_cache_.reserve(data_.materials.size() * 2 + 16);
    solid_by_db_id_.reserve(data_.solids.size() + 16);
    solid_by_sig_.reserve(data_.solids.size() + 16);
    vol_by_key_.reserve(data_.logical_volumes.size() + 16);
    vol_by_sig_.reserve(data_.logical_volumes.size() + 16);
    has_sens_cache_.reserve(data_.logical_volumes.size() + 16);
    has_foreign_cache_.reserve(data_.logical_volumes.size() + 16);

    for (const auto& s : opts_.subsystems) {
      if (!s.empty()) sub_include_.insert(toUpper(s));
    }
    for (const auto& s : opts_.exclude_subsystems) {
      if (!s.empty()) sub_exclude_.insert(toUpper(s));
    }

    TGeoManager& mgr = desc_.manager();
    if (auto* et = mgr.GetElementTable()) {
      if (!et->HasDefaultElements()) et->BuildDefaultElements();
    }
    if (auto* meds = mgr.GetListOfMedia()) {
      next_medium_id_ = meds->GetEntries() + 100;
    }

    if (sens_.isValid() && !opts_.sensitive_type_override.empty()) {
      sens_.setType(opts_.sensitive_type_override);
      sd_type_configured_ = true;
    }
  }

  bool subsystemAccepted(const std::string& sub) const {
    if (sub_include_.empty() && sub_exclude_.empty()) return true;
    std::string up = toUpper(sub);
    if (!sub_include_.empty() && sub_include_.count(up) == 0) return false;
    if (!sub_exclude_.empty() && sub_exclude_.count(up) > 0) return false;
    return true;
  }

  /// Return true if `lvol_id` is a non-sensitive Air/Vacuum/Assembly container
  /// with at least one daughter (safe to transparently unwrap when separating
  /// nested subdetectors into per-subdetector DetElements without introducing
  /// overlapping air envelopes).
  bool isTransparentContainer(int64_t lvol_id) const {
    const auto lit = data_.logical_volumes.find(lvol_id);
    if (lit == data_.logical_volumes.end()) return false;
    const LogicalVolumeRecord& rec = lit->second;
    if (rec.is_sensitive) return false;
    auto cit = data_.children_by_parent.find(lvol_id);
    if (cit == data_.children_by_parent.end() || cit->second.empty()) return false;

    const auto sit = data_.solids.find(rec.solid_id);
    if (sit != data_.solids.end() && sit->second.shape_type == "assembly") {
      return true;
    }
    if (!rec.material_id.has_value()) return true;
    const auto mit = data_.materials.find(*rec.material_id);
    if (mit == data_.materials.end()) return true;
    const MaterialRecord& mat = mit->second;
    if (mat.state == "vacuum" || mat.state == "gas" || mat.density_g_cm3 <= 1e-12) return true;
    std::string mup = toUpper(mat.name);
    return mup == "AIR" || mup == "VACUUM";
  }

  /// Return true if `lvol_id` or any descendant belongs to a subsystem rejected
  /// by the active include/exclude filter.
  bool hasForeignSubsystemInSubtree(int64_t lvol_id) {
    if (sub_include_.empty() && sub_exclude_.empty()) return false;
    auto it = has_foreign_cache_.find(lvol_id);
    if (it != has_foreign_cache_.end()) return it->second;

    has_foreign_cache_[lvol_id] = false;
    const auto lit = data_.logical_volumes.find(lvol_id);
    if (lit == data_.logical_volumes.end()) return false;

    bool found = !subsystemAccepted(lit->second.subsystem);
    auto cit = data_.children_by_parent.find(lvol_id);
    if (cit != data_.children_by_parent.end()) {
      for (const PlacementRecord& pl : cit->second) {
        if (hasForeignSubsystemInSubtree(pl.child_vol_id)) {
          found = true;
        }
      }
    }
    has_foreign_cache_[lvol_id] = found;
    return found;
  }

  struct UnwrappedRoot {
    int64_t vol_id{0};
    RigidTransform transform;
  };

  /// Recursively collect maximal matching subtrees under `parent_vol_id`,
  /// unwrapping transparent Air/Vacuum/Assembly envelopes (such as ALEPH's
  /// `CDET`, `ECEA`/`ECEB`, and `HCBL`/`HBAL`/`HBAR`) while accumulating exact
  /// rigid transforms so nested subdetectors (e.g. `VD`/`IT`/`TP` inside `CDET`,
  /// `MUB1` inside `HBAR`) become clean, non-overlapping top-level placements.
  void collectSubtreeRoots(int64_t parent_vol_id,
                           const RigidTransform& t_acc,
                           std::vector<UnwrappedRoot>& out) {
    auto cit = data_.children_by_parent.find(parent_vol_id);
    if (cit == data_.children_by_parent.end()) return;
    for (const PlacementRecord& pl : cit->second) {
      const auto lit = data_.logical_volumes.find(pl.child_vol_id);
      if (lit == data_.logical_volumes.end()) continue;
      RigidTransform t_child = composeRigid(t_acc, pl.transform);
      if (subsystemAccepted(lit->second.subsystem)) {
        if (isTransparentContainer(pl.child_vol_id) && hasForeignSubsystemInSubtree(pl.child_vol_id)) {
          collectSubtreeRoots(pl.child_vol_id, t_child, out);
        } else {
          out.push_back(UnwrappedRoot{pl.child_vol_id, t_child});
        }
      } else if (isTransparentContainer(pl.child_vol_id)) {
        collectSubtreeRoots(pl.child_vol_id, t_child, out);
      }
    }
  }

  bool hasSensitiveInSubtree(int64_t lvol_id) {
    if (!sens_.isValid()) return false;
    auto it = has_sens_cache_.find(lvol_id);
    if (it != has_sens_cache_.end()) return it->second;

    // Guard against re-entrancy (already validated acyclic)
    has_sens_cache_[lvol_id] = false;
    const auto lit = data_.logical_volumes.find(lvol_id);
    if (lit == data_.logical_volumes.end()) return false;

    bool found = lit->second.is_sensitive;
    auto cit = data_.children_by_parent.find(lvol_id);
    if (cit != data_.children_by_parent.end()) {
      for (const PlacementRecord& pl : cit->second) {
        if (hasSensitiveInSubtree(pl.child_vol_id)) {
          found = true;
        }
      }
    }
    has_sens_cache_[lvol_id] = found;
    return found;
  }

  dd4hep::Material getOrCreateMaterial(int64_t mat_id) {
    auto it = material_cache_.find(mat_id);
    if (it != material_cache_.end()) return it->second;

    const auto mit = data_.materials.find(mat_id);
    if (mit == data_.materials.end()) {
      return desc_.air();
    }
    const MaterialRecord& rec = mit->second;

    // Vacuum guard: Geant4 requires Z >= 1 and rho > 0 on G4Material
    if (rec.state == "vacuum" || rec.density_g_cm3 <= 1e-12 ||
        (!rec.is_mixture && rec.z_eff.value_or(0.0) <= 0.0)) {
      TGeoManager& mgr_vac = desc_.manager();
      TGeoMedium* vmed = mgr_vac.GetMedium("Vacuum");
      if (!vmed) {
        auto* vmat = new TGeoMaterial("Vacuum", 1.008, 1.0, 1e-25);
        vmat->SetState(TGeoMaterial::kMatStateGas);
        vmed = new TGeoMedium("Vacuum", next_medium_id_++, vmat);
      }
      dd4hep::Material vac(vmed);
      material_cache_.emplace(mat_id, vac);
      return vac;
    }

    TGeoManager& mgr = desc_.manager();
    if (TGeoMedium* existing = mgr.GetMedium(rec.name.c_str())) {
      dd4hep::Material m(existing);
      material_cache_.emplace(mat_id, m);
      return m;
    }

    TGeoMaterial* tmat = nullptr;
    if (rec.is_mixture && !rec.components.empty()) {
      auto* mix = new TGeoMixture(rec.name.c_str(), static_cast<int>(rec.components.size()), rec.density_g_cm3);
      TGeoElementTable* eltab = mgr.GetElementTable();
      for (const auto& comp : rec.components) {
        if (comp.component_type == "element") {
          TGeoElement* el = eltab ? eltab->FindElement(comp.component_name.c_str()) : nullptr;
          if (!el) {
            auto eit = data_.elements_by_symbol.find(comp.component_name);
            if (eit == data_.elements_by_symbol.end()) {
              eit = data_.elements_by_name.find(comp.component_name);
            }
            if (eit != data_.elements_by_symbol.end() && eit != data_.elements_by_name.end()) {
              el = new TGeoElement(eit->second.symbol.c_str(), eit->second.name.c_str(),
                                   static_cast<int>(std::lround(eit->second.z)), eit->second.a);
            }
          }
          if (el) {
            if (comp.frac_type == "atom") {
              mix->AddElement(el, std::max(1, static_cast<int>(std::lround(comp.fraction))));
            } else {
              mix->AddElement(el, comp.fraction);
            }
          }
        } else {
          auto cid_it = data_.material_id_by_name.find(comp.component_name);
          if (cid_it != data_.material_id_by_name.end() && cid_it->second != mat_id) {
            dd4hep::Material cmat = getOrCreateMaterial(cid_it->second);
            if (cmat.isValid() && cmat->GetMaterial()) {
              mix->AddElement(cmat->GetMaterial(), comp.fraction);
            }
          }
        }
      }
      if (rec.radlen_mm.has_value() && *rec.radlen_mm > 0.0) {
        mix->SetRadLen(*rec.radlen_mm * dd4hep::mm, rec.intlen_mm.value_or(0.0) * dd4hep::mm);
      }
      mix->SetState(toTGeoState(rec.state));
      tmat = mix;
    } else {
      double z = std::max(1.0, rec.z_eff.value_or(7.2));
      double a = std::max(1.008, rec.a_eff.value_or(2.0 * z));
      double rad_cm = rec.radlen_mm.has_value() ? (*rec.radlen_mm * dd4hep::mm) : 0.0;
      double int_cm = rec.intlen_mm.has_value() ? (*rec.intlen_mm * dd4hep::mm) : 0.0;
      tmat = new TGeoMaterial(rec.name.c_str(), a, z, rec.density_g_cm3, rad_cm, int_cm);
      tmat->SetState(toTGeoState(rec.state));
    }

    auto* tmed = new TGeoMedium(rec.name.c_str(), next_medium_id_++, tmat);
    dd4hep::Material result(tmed);
    material_cache_.emplace(mat_id, result);
    ++stats_.created_materials;
    return result;
  }

  struct DedupSolid {
    std::size_t canonical_id{0};
    bool is_assembly{false};
    dd4hep::Solid solid;
  };

  const DedupSolid& getOrCreateSolid(int64_t solid_id, bool reflect_z = false) {
    const uint64_t skey = (static_cast<uint64_t>(solid_id) << 1) | (reflect_z ? 1ULL : 0ULL);
    auto it = solid_by_db_id_.find(skey);
    if (it != solid_by_db_id_.end()) return it->second;

    const auto sit = data_.solids.find(solid_id);
    if (sit == data_.solids.end()) {
      throw std::runtime_error("LepacyGeometryBuilder: missing solid_id " + std::to_string(solid_id));
    }
    const SolidRecord& rec = sit->second;

    if (rec.shape_type == "assembly") {
      DedupSolid ds{0, true, dd4hep::Solid()};
      return solid_by_db_id_.emplace(skey, ds).first->second;
    }

    std::string sig;
    if (rec.shape_type == "boolean") {
      const auto bit = data_.boolean_ops.find(solid_id);
      if (bit == data_.boolean_ops.end()) {
        throw std::runtime_error("LepacyGeometryBuilder: missing boolean_ops row for solid '" + rec.name + "'");
      }
      const BooleanOpRecord& bop = bit->second;
      RigidTransform btr_eff = reflect_z ? leftReflectZ(bop.transform) : bop.transform;
      RigidTransform btr_proper;
      bool right_refl = factorReflection(btr_eff, btr_proper);
      const DedupSolid& left = getOrCreateSolid(bop.left_solid_id, reflect_z);
      const DedupSolid& right = getOrCreateSolid(bop.right_solid_id, right_refl);

      if (opts_.deduplicate_solids) {
        sig = "B|" + bop.op + "|" + std::to_string(left.canonical_id) + "|" + std::to_string(right.canonical_id) +
              "|" + transformKey(btr_proper);
        auto dup_it = solid_by_sig_.find(sig);
        if (dup_it != solid_by_sig_.end()) {
          ++stats_.reused_solids;
          return solid_by_db_id_.emplace(skey, dup_it->second).first->second;
        }
      }

      std::string sname = allocUniqueSolidName(sanitizeName(rec.name) + (reflect_z ? "_rz" : ""));
      dd4hep::Solid sol = makeBooleanSolid(sname, bop.op, left.solid, right.solid, btr_proper);
      DedupSolid ds{++next_solid_canonical_id_, false, sol};
      ++stats_.unique_solids;
      if (opts_.deduplicate_solids) solid_by_sig_.emplace(sig, ds);
      return solid_by_db_id_.emplace(skey, ds).first->second;
    }

    const bool z_symmetric = (rec.shape_type == "box" || rec.shape_type == "tube" ||
                              rec.shape_type == "eltube" || rec.shape_type == "hype");
    const bool eff_refl = reflect_z && !z_symmetric;

    if (opts_.deduplicate_solids) {
      sig = rec.shape_type + (eff_refl ? "|RZ|" : "|") + rec.params_json;
      auto dup_it = solid_by_sig_.find(sig);
      if (dup_it != solid_by_sig_.end()) {
        ++stats_.reused_solids;
        return solid_by_db_id_.emplace(skey, dup_it->second).first->second;
      }
    }

    std::string sname = allocUniqueSolidName(sanitizeName(rec.name) + (eff_refl ? "_rz" : ""));
    dd4hep::Solid sol = makePrimitiveSolid(sname, rec.shape_type, rec.params_json, eff_refl);
    DedupSolid ds{++next_solid_canonical_id_, false, sol};
    ++stats_.unique_solids;
    if (opts_.deduplicate_solids) solid_by_sig_.emplace(sig, ds);
    return solid_by_db_id_.emplace(skey, ds).first->second;
  }

  struct DedupVolume {
    std::size_t canonical_id{0};
    bool is_empty_assembly{false};
    bool has_sensitive{false};
    dd4hep::Volume volume;
  };

  /// Bottom-up post-order construction & structural deduplication of DD4hep Volumes.
  /// `depth` is the depth of this volume below the subdetector's `system` placement
  /// (so its direct children sit at `depth + 1`, getting PhysVolID field `d{depth+1}`
  /// whenever they lead to sensitive volumes).
  const DedupVolume& getOrCreateVolume(int64_t lvol_id,
                                       int depth,
                                       bool filter_children_by_subsystem = false,
                                       bool reflect_z = false) {
    const bool subtree_sens = hasSensitiveInSubtree(lvol_id);
    // Passive volumes deduplicate depth-independently; sensitive branches include depth
    // so `d1..d10` PhysVolID bitfields never collide across depths.
    const int cache_depth = (subtree_sens && !filter_children_by_subsystem) ? depth : -1;
    const uint64_t vkey = (static_cast<uint64_t>(lvol_id) << 9) ^
                          static_cast<uint64_t>((cache_depth + 2) & 0x7F) ^
                          (filter_children_by_subsystem ? 0x80ULL : 0ULL) ^
                          (reflect_z ? 0x100ULL : 0ULL);

    auto it = vol_by_key_.find(vkey);
    if (it != vol_by_key_.end()) return it->second;

    const auto lit = data_.logical_volumes.find(lvol_id);
    if (lit == data_.logical_volumes.end()) {
      throw std::runtime_error("LepacyGeometryBuilder: missing logical_volume id " + std::to_string(lvol_id));
    }
    const LogicalVolumeRecord& rec = lit->second;
    const DedupSolid& dsol = getOrCreateSolid(rec.solid_id, reflect_z);

    struct ResolvedChild {
      std::size_t child_canonical_id{0};
      bool has_sensitive{false};
      dd4hep::Volume child_vol;
      RigidTransform proper_transform;
      std::string tkey;
    };
    std::vector<ResolvedChild> children;
    auto cit = data_.children_by_parent.find(lvol_id);
    if (cit != data_.children_by_parent.end()) {
      children.reserve(cit->second.size());
      for (const PlacementRecord& pl : cit->second) {
        if (filter_children_by_subsystem) {
          auto clit = data_.logical_volumes.find(pl.child_vol_id);
          if (clit != data_.logical_volumes.end() && !subsystemAccepted(clit->second.subsystem)) {
            continue;
          }
        }
        RigidTransform t_eff = reflect_z ? leftReflectZ(pl.transform) : pl.transform;
        RigidTransform t_proper;
        bool child_refl = factorReflection(t_eff, t_proper);
        const DedupVolume& cvol = getOrCreateVolume(pl.child_vol_id, depth + 1, false, child_refl);
        if (cvol.is_empty_assembly) {
          ++stats_.empty_assemblies_skipped;
          continue;
        }
        children.push_back(
            ResolvedChild{cvol.canonical_id, cvol.has_sensitive, cvol.volume, t_proper, transformKey(t_proper)});
      }
    }

    if (dsol.is_assembly && children.empty()) {
      DedupVolume empty_v{0, true, false, dd4hep::Volume()};
      return vol_by_key_.emplace(vkey, empty_v).first->second;
    }

    bool effective_assembly = dsol.is_assembly;
    if (!effective_assembly && opts_.promote_disjoint_mothers && !children.empty()) {
      std::size_t n_disjoint = 0;
      for (const auto& ch : children) {
        if (isDaughterBBoxDisjoint(dsol.solid, ch.child_vol, ch.proper_transform)) {
          ++n_disjoint;
        }
      }
      if (n_disjoint > 0) {
        effective_assembly = true;
        ++stats_.promoted_disjoint_mothers;
        dd4hep::printout(dd4hep::WARNING, "LepacyDD4hep",
                         "Promoting mother volume '%s' (%s) to Assembly: %zu/%zu daughter(s) lie completely outside "
                         "its legacy solid bounding box",
                         rec.name.c_str(), rec.source_path.c_str(), n_disjoint, children.size());
      }
    }

    const bool attach_sd = sens_.isValid() && rec.is_sensitive && !effective_assembly;
    bool any_child_sens = false;
    for (const auto& ch : children) {
      if (ch.has_sensitive) {
        any_child_sens = true;
        break;
      }
    }
    const bool vol_has_sens = attach_sd || any_child_sens;
    const std::string family = subsystemFamily(rec.subsystem);

    // Compute canonical bottom-up structural signature for Volume deduplication
    std::string vsig;
    if (opts_.deduplicate_volumes) {
      std::ostringstream os;
      os << (effective_assembly ? 'A' : 'V') << '|' << (effective_assembly ? 0 : dsol.canonical_id) << '|'
         << (effective_assembly ? -1 : (rec.material_id.has_value() ? *rec.material_id : -1)) << '|'
         << (attach_sd ? 1 : 0) << '|' << (attach_sd ? rec.sensitive_type : std::string{}) << '|'
         << (any_child_sens ? depth : -1);
      if (opts_.create_subsystem_vis) {
        os << '|' << family;
      }
      if (!children.empty()) {
        std::vector<std::size_t> order(children.size());
        for (std::size_t i = 0; i < children.size(); ++i) order[i] = i;
        std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
          if (children[a].child_canonical_id != children[b].child_canonical_id) {
            return children[a].child_canonical_id < children[b].child_canonical_id;
          }
          return children[a].tkey < children[b].tkey;
        });
        for (std::size_t idx : order) {
          os << ';' << children[idx].child_canonical_id << '@' << children[idx].tkey;
        }
      }
      vsig = os.str();
      auto dup_it = vol_by_sig_.find(vsig);
      if (dup_it != vol_by_sig_.end()) {
        ++stats_.reused_volumes;
        return vol_by_key_.emplace(vkey, dup_it->second).first->second;
      }
    }

    // Create the unique DD4hep Volume (or Assembly) once
    std::string vname = allocUniqueVolName(sanitizeName(rec.name));
    dd4hep::Volume vol;
    if (effective_assembly) {
      vol = dd4hep::Assembly(vname);
    } else {
      dd4hep::Material mat =
          rec.material_id.has_value() ? getOrCreateMaterial(*rec.material_id) : desc_.air();
      vol = dd4hep::Volume(vname, dsol.solid, mat);
    }

    if (opts_.create_subsystem_vis && !effective_assembly) {
      vol.setVisAttributes(getOrCreateSubsystemVis(family, rec.subsystem));
    }

    if (attach_sd) {
      if (!sd_type_configured_) {
        std::string stype = rec.sensitive_type.empty() ? "tracker" : rec.sensitive_type;
        sens_.setType(stype);
        sd_type_configured_ = true;
      }
      vol.setSensitiveDetector(sens_);
      ++stats_.sensitive_volumes;
    }

    // Place every surviving child with unique copy numbers per child Volume pointer,
    // and monotonic PhysVolID bitfield indices on sensitive branches.
    std::unordered_map<const TGeoVolume*, int> copy_counts;
    copy_counts.reserve(children.size() + 1);
    int sens_sibling_idx = 1;
    const int child_depth = depth + 1;
    const char* depth_field =
        (child_depth >= 1 && child_depth <= static_cast<int>(kDepthFieldNames.size()))
            ? kDepthFieldNames[static_cast<std::size_t>(child_depth - 1)]
            : nullptr;

    for (const auto& ch : children) {
      int copy_no = copy_counts[ch.child_vol.ptr()]++;
      dd4hep::PlacedVolume pv = placeFast(vol, ch.child_vol, copy_no, ch.proper_transform, stats_);
      if (ch.has_sensitive && depth_field) {
        pv.addPhysVolID(depth_field, sens_sibling_idx++);
        ++stats_.sensitive_placements;
      }
    }

    DedupVolume dv{++next_vol_canonical_id_, false, vol_has_sens, vol};
    ++stats_.unique_volumes;
    if (opts_.deduplicate_volumes) vol_by_sig_.emplace(vsig, dv);
    return vol_by_key_.emplace(vkey, dv).first->second;
  }

  void addMagneticFields() {
    if (!opts_.load_fields) return;
    for (const auto& f : data_.magnetic_fields) {
      if (f.field_type == "solenoid_uniform") {
        auto* sf = new dd4hep::SolenoidField();
        sf->innerField = f.bz * dd4hep::tesla;
        sf->outerField = 0.0;
        sf->innerRadius = f.r_max_mm.value_or(1e6) * dd4hep::mm;
        sf->outerRadius = sf->innerRadius;
        sf->minZ = f.z_min_mm.value_or(-1e6) * dd4hep::mm;
        sf->maxZ = f.z_max_mm.value_or(1e6) * dd4hep::mm;
        dd4hep::CartesianField cf;
        cf.assign(sf, f.name, "solenoid");
        desc_.add(cf);
        ++stats_.magnetic_fields_added;
      } else {
        auto* cf_obj = new dd4hep::ConstantField();
        cf_obj->field_type = dd4hep::CartesianField::MAGNETIC;
        cf_obj->direction = dd4hep::Direction(f.bx * dd4hep::tesla, f.by * dd4hep::tesla, f.bz * dd4hep::tesla);
        dd4hep::CartesianField cf;
        cf.assign(cf_obj, f.name, "constant");
        desc_.add(cf);
        ++stats_.magnetic_fields_added;
      }
    }
  }

  std::string allocUniqueVolName(const std::string& base) {
    TGeoManager& mgr = desc_.manager();
    if (used_vol_names_.count(base) == 0 && !mgr.GetVolume(base.c_str())) {
      used_vol_names_.insert(base);
      return base;
    }
    for (std::size_t k = 2;; ++k) {
      std::string cand = base + "_" + std::to_string(k);
      if (used_vol_names_.count(cand) == 0 && !mgr.GetVolume(cand.c_str())) {
        used_vol_names_.insert(cand);
        return cand;
      }
    }
  }

 private:
  std::string allocUniqueSolidName(const std::string& base) {
    if (used_solid_names_.insert(base).second) return base;
    for (std::size_t k = 2;; ++k) {
      std::string cand = base + "_" + std::to_string(k);
      if (used_solid_names_.insert(cand).second) return cand;
    }
  }

  dd4hep::VisAttr getOrCreateSubsystemVis(const std::string& family, const std::string& raw_sub) {
    auto it = vis_by_family_.find(family);
    if (it != vis_by_family_.end()) return it->second;

    std::string vname = "LEPacyVis_" + sanitizeName(family);
    dd4hep::VisAttr va = desc_.visAttributes(vname);
    if (!va.isValid()) {
      va = dd4hep::VisAttr(vname);
      if (family == "DELF" || raw_sub == "DELF" || family == "ALEF" || raw_sub == "ALEF" ||
          family == "OPAL" || raw_sub == "OPAL") {
        va.setVisible(false);
        va.setShowDaughters(true);
      } else {
        static const float kPalette[][3] = {
            {0.20f, 0.60f, 0.90f}, {0.90f, 0.35f, 0.25f}, {0.25f, 0.75f, 0.40f},
            {0.92f, 0.72f, 0.18f}, {0.62f, 0.38f, 0.85f}, {0.18f, 0.78f, 0.78f},
            {0.90f, 0.45f, 0.70f}, {0.65f, 0.65f, 0.68f}, {0.85f, 0.55f, 0.20f},
            {0.35f, 0.50f, 0.88f},
        };
        std::size_t h = std::hash<std::string>{}(family) % (sizeof(kPalette) / sizeof(kPalette[0]));
        va.setVisible(true);
        va.setShowDaughters(true);
        va.setColor(0.85f, kPalette[h][0], kPalette[h][1], kPalette[h][2]);
      }
      desc_.add(va);
    }
    vis_by_family_.emplace(family, va);
    return va;
  }

  static dd4hep::Solid makeBooleanSolid(const std::string& name,
                                        const std::string& op,
                                        const dd4hep::Solid& left,
                                        const dd4hep::Solid& right,
                                        const RigidTransform& t) {
    if (t.isIdentity()) {
      if (op == "union") return dd4hep::UnionSolid(name, left, right);
      if (op == "subtraction") return dd4hep::SubtractionSolid(name, left, right);
      if (op == "intersection") return dd4hep::IntersectionSolid(name, left, right);
    } else if (t.isPureTranslation()) {
      dd4hep::Position pos(t.tx * dd4hep::mm, t.ty * dd4hep::mm, t.tz * dd4hep::mm);
      if (op == "union") return dd4hep::UnionSolid(name, left, right, pos);
      if (op == "subtraction") return dd4hep::SubtractionSolid(name, left, right, pos);
      if (op == "intersection") return dd4hep::IntersectionSolid(name, left, right, pos);
    } else if (t.isPureRotation()) {
      dd4hep::Rotation3D rot = toDD4hepRotation(t);
      if (op == "union") return dd4hep::UnionSolid(name, left, right, rot);
      if (op == "subtraction") return dd4hep::SubtractionSolid(name, left, right, rot);
      if (op == "intersection") return dd4hep::IntersectionSolid(name, left, right, rot);
    } else {
      dd4hep::Transform3D tr = toDD4hepTransform(t);
      if (op == "union") return dd4hep::UnionSolid(name, left, right, tr);
      if (op == "subtraction") return dd4hep::SubtractionSolid(name, left, right, tr);
      if (op == "intersection") return dd4hep::IntersectionSolid(name, left, right, tr);
    }
    throw std::runtime_error("LepacyGeometryBuilder: unknown boolean op '" + op + "' for solid '" + name + "'");
  }

  static dd4hep::Solid makePrimitiveSolid(const std::string& name,
                                          const std::string& shape_type,
                                          const std::string& params_json,
                                          bool reflect_z = false) {
    const json p = json::parse(params_json);

    if (shape_type == "box") {
      return dd4hep::Box(name, p.at("dx").get<double>() * dd4hep::mm, p.at("dy").get<double>() * dd4hep::mm,
                         p.at("dz").get<double>() * dd4hep::mm);
    }

    if (shape_type == "tube") {
      double rmin = p.at("rmin").get<double>() * dd4hep::mm;
      double rmax = p.at("rmax").get<double>() * dd4hep::mm;
      double dz = p.at("dz").get<double>() * dd4hep::mm;
      double phi0 = p.value("phi_start", 0.0) * dd4hep::rad;
      double dphi = p.value("phi_delta", 2.0 * M_PI) * dd4hep::rad;
      return dd4hep::Tube(name, rmin, rmax, dz, phi0, phi0 + dphi);
    }

    if (shape_type == "cone") {
      double dz = p.at("dz").get<double>() * dd4hep::mm;
      double rmin1 = p.at("rmin1").get<double>() * dd4hep::mm;
      double rmax1 = p.at("rmax1").get<double>() * dd4hep::mm;
      double rmin2 = p.at("rmin2").get<double>() * dd4hep::mm;
      double rmax2 = p.at("rmax2").get<double>() * dd4hep::mm;
      if (reflect_z) {
        std::swap(rmin1, rmin2);
        std::swap(rmax1, rmax2);
      }
      double phi0 = p.value("phi_start", 0.0) * dd4hep::rad;
      double dphi = p.value("phi_delta", 2.0 * M_PI) * dd4hep::rad;
      return dd4hep::ConeSegment(name, dz, rmin1, rmax1, rmin2, rmax2, phi0, phi0 + dphi);
    }

    if (shape_type == "polycone") {
      double phi0 = p.at("phi_start").get<double>() * dd4hep::rad;
      double dphi = p.at("phi_delta").get<double>() * dd4hep::rad;
      auto z = p.at("z").get<std::vector<double>>();
      auto rmin = p.at("rmin").get<std::vector<double>>();
      auto rmax = p.at("rmax").get<std::vector<double>>();
      if (reflect_z) {
        std::reverse(z.begin(), z.end());
        std::reverse(rmin.begin(), rmin.end());
        std::reverse(rmax.begin(), rmax.end());
        for (double& zv : z) zv = -zv;
      }
      for (std::size_t i = 0; i < z.size(); ++i) {
        z[i] *= dd4hep::mm;
        rmin[i] *= dd4hep::mm;
        rmax[i] *= dd4hep::mm;
      }
      return dd4hep::Polycone(name, phi0, dphi, rmin, rmax, z);
    }

    if (shape_type == "polyhedra") {
      int nsides = p.at("num_sides").get<int>();
      double phi0 = p.at("phi_start").get<double>() * dd4hep::rad;
      double dphi = p.at("phi_delta").get<double>() * dd4hep::rad;
      auto z = p.at("z").get<std::vector<double>>();
      auto rmin = p.at("rmin").get<std::vector<double>>();
      auto rmax = p.at("rmax").get<std::vector<double>>();
      if (reflect_z) {
        std::reverse(z.begin(), z.end());
        std::reverse(rmin.begin(), rmin.end());
        std::reverse(rmax.begin(), rmax.end());
        for (double& zv : z) zv = -zv;
      }
      for (std::size_t i = 0; i < z.size(); ++i) {
        z[i] *= dd4hep::mm;
        rmin[i] *= dd4hep::mm;
        rmax[i] *= dd4hep::mm;
      }
      return dd4hep::Polyhedra(name, nsides, phi0, dphi, z, rmin, rmax);
    }

    if (shape_type == "trd") {
      double dx1 = p.at("dx1").get<double>() * dd4hep::mm;
      double dx2 = p.at("dx2").get<double>() * dd4hep::mm;
      double dy1 = p.at("dy1").get<double>() * dd4hep::mm;
      double dy2 = p.at("dy2").get<double>() * dd4hep::mm;
      if (reflect_z) {
        std::swap(dx1, dx2);
        std::swap(dy1, dy2);
      }
      return dd4hep::Trd2(name, dx1, dx2, dy1, dy2, p.at("dz").get<double>() * dd4hep::mm);
    }

    if (shape_type == "trap") {
      // Geant4's G4Trap::CheckParameters() / MakePlanes() rejects exact 0.0 wedge edges
      // (e.g. OPAL EE triangular-prism blocks EEE6/EEE8/EET5) and tiny single-precision
      // non-coplanarity drift (e.g. OPAL EB lead-glass blocks EBPB with ~1e-5 slope drift).
      // Clamp half-lengths to >= 1e-3 mm and project side slopes to exact coplanarity.
      double dz = std::max(1e-3, p.at("dz").get<double>());
      double h1 = std::max(1e-3, p.at("h1").get<double>());
      double bl1 = std::max(1e-3, p.at("bl1").get<double>());
      double tl1 = std::max(1e-3, p.at("tl1").get<double>());
      double h2 = std::max(1e-3, p.at("h2").get<double>());
      double bl2 = std::max(1e-3, p.at("bl2").get<double>());
      double tl2 = std::max(1e-3, p.at("tl2").get<double>());
      double a1 = p.at("alpha1").get<double>();
      double a2 = p.at("alpha2").get<double>();
      double theta = p.at("theta").get<double>();
      double phi = p.at("phi").get<double>();
      if (std::abs(a1 - a2) > 0.0 && std::abs(a1 - a2) < 1e-3) {
        double am = 0.5 * (a1 + a2);
        a1 = am;
        a2 = am;
      }
      double s1 = (tl1 - bl1) / h1;
      double s2 = (tl2 - bl2) / h2;
      if (std::abs(s1 - s2) > 1e-9 && std::abs(s1 - s2) < 1e-2) {
        double sm = 0.5 * (s1 + s2);
        double m1 = 0.5 * (bl1 + tl1);
        double m2 = 0.5 * (bl2 + tl2);
        bl1 = std::max(1e-3, m1 - 0.5 * sm * h1);
        tl1 = std::max(1e-3, m1 + 0.5 * sm * h1);
        bl2 = std::max(1e-3, m2 - 0.5 * sm * h2);
        tl2 = std::max(1e-3, m2 + 0.5 * sm * h2);
      }
      if (reflect_z) {
        std::swap(h1, h2);
        std::swap(bl1, bl2);
        std::swap(tl1, tl2);
        std::swap(a1, a2);
        phi += M_PI;
      }
      return dd4hep::Trap(name, dz * dd4hep::mm, theta * dd4hep::rad, phi * dd4hep::rad,
                          h1 * dd4hep::mm, bl1 * dd4hep::mm, tl1 * dd4hep::mm, a1 * dd4hep::rad,
                          h2 * dd4hep::mm, bl2 * dd4hep::mm, tl2 * dd4hep::mm, a2 * dd4hep::rad);
    }

    if (shape_type == "arb8") {
      double dz = p.at("dz").get<double>() * dd4hep::mm;
      const auto& verts = p.at("vertices");
      double xy[16];
      for (std::size_t i = 0; i < 8; ++i) {
        std::size_t src = reflect_z ? ((i + 4) % 8) : i;
        xy[2 * i] = verts.at(src).at(0).get<double>() * dd4hep::mm;
        xy[2 * i + 1] = verts.at(src).at(1).get<double>() * dd4hep::mm;
      }
      return dd4hep::EightPointSolid(name, dz, xy);
    }

    if (shape_type == "sphere") {
      double rmin = p.at("rmin").get<double>() * dd4hep::mm;
      double rmax = p.at("rmax").get<double>() * dd4hep::mm;
      double th0 = p.at("theta_start").get<double>() * dd4hep::rad;
      double dth = p.at("theta_delta").get<double>() * dd4hep::rad;
      if (reflect_z) {
        th0 = M_PI * dd4hep::rad - (th0 + dth);
      }
      double phi0 = p.at("phi_start").get<double>() * dd4hep::rad;
      double dphi = p.at("phi_delta").get<double>() * dd4hep::rad;
      return dd4hep::Sphere(name, rmin, rmax, th0, th0 + dth, phi0, phi0 + dphi);
    }

    if (shape_type == "paraboloid") {
      double rlo = p.at("rlo").get<double>() * dd4hep::mm;
      double rhi = p.at("rhi").get<double>() * dd4hep::mm;
      if (reflect_z) std::swap(rlo, rhi);
      return dd4hep::Paraboloid(name, rlo, rhi, p.at("dz").get<double>() * dd4hep::mm);
    }

    if (shape_type == "eltube") {
      return dd4hep::EllipticalTube(name, p.at("dx").get<double>() * dd4hep::mm, p.at("dy").get<double>() * dd4hep::mm,
                                    p.at("dz").get<double>() * dd4hep::mm);
    }

    if (shape_type == "hype") {
      return dd4hep::Hyperboloid(name, p.at("rmin").get<double>() * dd4hep::mm,
                                 p.at("stereo_in").get<double>() * dd4hep::rad, p.at("rmax").get<double>() * dd4hep::mm,
                                 p.at("stereo_out").get<double>() * dd4hep::rad, p.at("dz").get<double>() * dd4hep::mm);
    }

    if (shape_type == "cut_tube") {
      double rmin = p.at("rmin").get<double>() * dd4hep::mm;
      double rmax = p.at("rmax").get<double>() * dd4hep::mm;
      double dz = p.at("dz").get<double>() * dd4hep::mm;
      double phi0 = p.at("phi_start").get<double>() * dd4hep::rad;
      double dphi = p.at("phi_delta").get<double>() * dd4hep::rad;
      const auto& nl = p.at("n_low");
      const auto& nh = p.at("n_high");
      double lx = nl.at(0).get<double>(), ly = nl.at(1).get<double>(), lz = nl.at(2).get<double>();
      double hx = nh.at(0).get<double>(), hy = nh.at(1).get<double>(), hz = nh.at(2).get<double>();
      if (reflect_z) {
        std::swap(lx, hx);
        std::swap(ly, hy);
        double tmp = lz;
        lz = -hz;
        hz = -tmp;
      }
      return dd4hep::CutTube(name, rmin, rmax, dz, phi0, phi0 + dphi, lx, ly, lz, hx, hy, hz);
    }

    if (shape_type == "tessellated") {
      const auto& jverts = p.at("vertices");
      const auto& jfacets = p.at("facets");
      std::vector<dd4hep::TessellatedSolid::Vertex> verts;
      verts.reserve(jverts.size());
      const double zsgn = reflect_z ? -1.0 : 1.0;
      for (const auto& v : jverts) {
        verts.emplace_back(v.at(0).get<double>() * dd4hep::mm, v.at(1).get<double>() * dd4hep::mm,
                           zsgn * v.at(2).get<double>() * dd4hep::mm);
      }
      dd4hep::TessellatedSolid ts(name, verts);
      for (const auto& f : jfacets) {
        if (f.size() == 3) {
          ts.addFacet(f.at(0).get<int>(), f.at(1).get<int>(), f.at(2).get<int>());
        } else if (f.size() == 4) {
          ts.addFacet(f.at(0).get<int>(), f.at(1).get<int>(), f.at(2).get<int>(), f.at(3).get<int>());
        }
      }
      ts->CloseShape(/*check=*/true, /*fixFlipped=*/true, /*verbose=*/false);
      return ts;
    }

    throw std::runtime_error("LepacyGeometryBuilder: unsupported shape_type '" + shape_type + "' for '" + name + "'");
  }

  dd4hep::Detector& desc_;
  const EpochData& data_;
  const BuildOptions& opts_;
  BuildStats& stats_;
  dd4hep::SensitiveDetector sens_;
  bool sd_type_configured_{false};

  std::unordered_set<std::string> sub_include_;
  std::unordered_set<std::string> sub_exclude_;

  int next_medium_id_{100};
  std::size_t next_solid_canonical_id_{0};
  std::size_t next_vol_canonical_id_{0};

  std::unordered_map<int64_t, dd4hep::Material> material_cache_;
  std::unordered_map<uint64_t, DedupSolid> solid_by_db_id_;
  std::unordered_map<std::string, DedupSolid> solid_by_sig_;
  std::unordered_map<uint64_t, DedupVolume> vol_by_key_;
  std::unordered_map<std::string, DedupVolume> vol_by_sig_;
  std::unordered_map<int64_t, bool> has_sens_cache_;
  std::unordered_map<int64_t, bool> has_foreign_cache_;
  std::unordered_map<std::string, dd4hep::VisAttr> vis_by_family_;
  std::unordered_set<std::string> used_solid_names_;
  std::unordered_set<std::string> used_vol_names_;
};

}  // namespace

dd4hep::DetElement buildGeometry(dd4hep::Detector& description,
                                 const EpochData& data,
                                 const std::string& det_name,
                                 int det_id,
                                 const BuildOptions& opts,
                                 BuildStats* out_stats) {
  auto t0 = std::chrono::steady_clock::now();

  BuildStats stats;
  BuilderContext ctx(description, data, opts, stats);
  ctx.addMagneticFields();

  dd4hep::DetElement sdet(det_name, det_id);
  dd4hep::Volume world = description.worldVolume();

  if (data.root_placements.empty()) {
    throw std::runtime_error("LepacyGeometryBuilder: epoch '" + data.experiment + ":" + data.tag +
                             "' has no root placements (parent_vol_id IS NULL)");
  }

  if (opts.unwrap_root && data.root_placements.size() == 1) {
    // Unwrap the single detector envelope (e.g. DELPHI /DELF or ALEPH /ALEF and
    // any nested transparent air containers like CDET/ECEA/ECEB/HCBL/HBAR) and
    // place the selected maximal subtrees directly under `world` for this DetElement.
    const PlacementRecord& root_pl = data.root_placements.front();
    std::vector<BuilderContext::UnwrappedRoot> selected;
    ctx.collectSubtreeRoots(root_pl.child_vol_id, RigidTransform{}, selected);

    if (selected.empty()) {
      if (opts.verbose) {
        dd4hep::printout(dd4hep::INFO, "LepacyDD4hep",
                         "Subdetector %s (%s:%s): no matching subsystems in DB (placing empty assembly)",
                         det_name.c_str(), data.experiment.c_str(), data.tag.c_str());
      }
      std::string empty_name = ctx.allocUniqueVolName(sanitizeName(det_name) + "_empty");
      dd4hep::Assembly empty_asm(empty_name);
      dd4hep::PlacedVolume pv = world.placeVolume(empty_asm);
      pv.addPhysVolID("system", det_id);
      sdet.setPlacement(pv);
    } else if (selected.size() == 1) {
      const auto& item = selected.front();
      RigidTransform t_world_raw = composeRigid(root_pl.transform, item.transform);
      RigidTransform t_world;
      bool refl = factorReflection(t_world_raw, t_world);
      const auto& sub_vol = ctx.getOrCreateVolume(item.vol_id, /*depth=*/0, false, refl);
      if (!sub_vol.is_empty_assembly) {
        dd4hep::PlacedVolume pv = placeFast(world, sub_vol.volume, det_id, t_world, stats);
        pv.addPhysVolID("system", det_id);
        sdet.setPlacement(pv);
      } else {
        std::string empty_name = ctx.allocUniqueVolName(sanitizeName(det_name) + "_empty");
        dd4hep::Assembly empty_asm(empty_name);
        dd4hep::PlacedVolume pv = world.placeVolume(empty_asm);
        pv.addPhysVolID("system", det_id);
        sdet.setPlacement(pv);
      }
    } else {
      std::string env_name = ctx.allocUniqueVolName(sanitizeName(det_name) + "_envelope");
      dd4hep::Assembly envelope(env_name);
      std::unordered_map<const TGeoVolume*, int> copy_counts;
      int sens_d1 = 1;
      std::size_t placed_in_env = 0;
      for (const auto& item : selected) {
        RigidTransform t_item;
        bool refl = factorReflection(item.transform, t_item);
        const auto& sub_vol = ctx.getOrCreateVolume(item.vol_id, /*depth=*/1, false, refl);
        if (sub_vol.is_empty_assembly) {
          ++stats.empty_assemblies_skipped;
          continue;
        }
        int copy_no = copy_counts[sub_vol.volume.ptr()]++;
        dd4hep::PlacedVolume cpv = placeFast(envelope, sub_vol.volume, copy_no, t_item, stats);
        if (sub_vol.has_sensitive) {
          cpv.addPhysVolID("d1", sens_d1++);
          ++stats.sensitive_placements;
        }
        ++placed_in_env;
      }
      dd4hep::PlacedVolume pv = (placed_in_env > 0)
                                    ? placeFast(world, envelope, det_id, root_pl.transform, stats)
                                    : world.placeVolume(envelope);
      pv.addPhysVolID("system", det_id);
      sdet.setPlacement(pv);
    }
  } else if (data.root_placements.size() == 1) {
    const PlacementRecord& rp = data.root_placements.front();
    const bool has_filter = !opts.subsystems.empty() || !opts.exclude_subsystems.empty();
    RigidTransform t_root;
    bool refl = factorReflection(rp.transform, t_root);
    const auto& root_vol = ctx.getOrCreateVolume(rp.child_vol_id, /*depth=*/0, has_filter, refl);
    if (!root_vol.is_empty_assembly) {
      dd4hep::PlacedVolume pv = placeFast(world, root_vol.volume, rp.copy_no, t_root, stats);
      pv.addPhysVolID("system", det_id);
      sdet.setPlacement(pv);
    }
  } else {
    std::string env_name = ctx.allocUniqueVolName(sanitizeName(det_name) + "_envelope");
    dd4hep::Assembly envelope(env_name);
    std::unordered_map<const TGeoVolume*, int> copy_counts;
    int sens_d1 = 1;
    for (const PlacementRecord& rp : data.root_placements) {
      RigidTransform t_root;
      bool refl = factorReflection(rp.transform, t_root);
      const auto& rv = ctx.getOrCreateVolume(rp.child_vol_id, /*depth=*/1, false, refl);
      if (rv.is_empty_assembly) {
        ++stats.empty_assemblies_skipped;
        continue;
      }
      int copy_no = copy_counts[rv.volume.ptr()]++;
      dd4hep::PlacedVolume cpv = placeFast(envelope, rv.volume, copy_no, t_root, stats);
      if (rv.has_sensitive) {
        cpv.addPhysVolID("d1", sens_d1++);
        ++stats.sensitive_placements;
      }
    }
    dd4hep::PlacedVolume pv = world.placeVolume(envelope);
    pv.addPhysVolID("system", det_id);
    sdet.setPlacement(pv);
  }

  auto t1 = std::chrono::steady_clock::now();
  stats.build_time_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();

  if (opts.verbose) {
    dd4hep::printout(dd4hep::INFO, "LepacyDD4hep",
                     "Built %s:%s (%s) in %.1f ms | materials: %zu | solids: %zu unique (%zu reused) | "
                     "volumes: %zu unique (%zu reused, %zu sens) | placements: %zu (id=%zu, tr=%zu, rot=%zu, gen=%zu) "
                     "| fields: %zu",
                     data.experiment.c_str(), data.tag.c_str(), det_name.c_str(), stats.build_time_ms,
                     stats.created_materials, stats.unique_solids, stats.reused_solids, stats.unique_volumes,
                     stats.reused_volumes, stats.sensitive_volumes, stats.total_placements, stats.identity_placements,
                     stats.translation_placements, stats.rotation_placements, stats.general_placements,
                     stats.magnetic_fields_added);
  }

  if (out_stats) {
    *out_stats = stats;
  }
  return sdet;
}

dd4hep::DetElement buildGeometryFromSQLite(dd4hep::Detector& description,
                                           const LoadOptions& load_opts,
                                           const std::string& det_name,
                                           int det_id,
                                           const BuildOptions& build_opts,
                                           BuildStats* out_stats) {
  auto t0 = std::chrono::steady_clock::now();
  auto cached = loadEpochCached(load_opts);
  auto t1 = std::chrono::steady_clock::now();
  double load_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();

  BuildOptions eff_opts = build_opts;
  if (eff_opts.subsystems.empty() && !load_opts.subsystems.empty()) {
    eff_opts.subsystems = load_opts.subsystems;
  }
  if (eff_opts.exclude_subsystems.empty() && !load_opts.exclude_subsystems.empty()) {
    eff_opts.exclude_subsystems = load_opts.exclude_subsystems;
  }

  BuildStats local_stats;
  dd4hep::DetElement sdet = buildGeometry(description, *cached, det_name, det_id, eff_opts, &local_stats);
  local_stats.load_time_ms = load_ms;

  if (out_stats) {
    *out_stats = local_stats;
  }
  return sdet;
}

}  // namespace lepacy
