#include "LepacyGeometryBuilder.h"

#include <DD4hep/DetFactoryHelper.h>
#include <DD4hep/Printout.h>

#include <cstdlib>
#include <sstream>
#include <string>
#include <unordered_set>

namespace {

std::string expandEnvVars(const std::string& input) {
  std::string out;
  out.reserve(input.size());
  for (std::size_t i = 0; i < input.size();) {
    if (input[i] == '$' && i + 1 < input.size() && input[i + 1] == '{') {
      std::size_t end = input.find('}', i + 2);
      if (end != std::string::npos) {
        std::string var = input.substr(i + 2, end - (i + 2));
        const char* val = std::getenv(var.c_str());
        if (val) out.append(val);
        i = end + 1;
        continue;
      }
    }
    out.push_back(input[i++]);
  }
  return out;
}

bool parseBoolAttr(const dd4hep::xml::DetElement& x_det, const char* attr, bool default_val) {
  dd4hep::xml::Strng_t key(attr);
  if (!x_det.hasAttr(key)) return default_val;
  std::string v = x_det.attr<std::string>(key);
  return v == "1" || v == "true" || v == "TRUE" || v == "yes" || v == "on";
}

std::string getStringAttr(const dd4hep::xml::DetElement& x_det, const char* attr, const std::string& def = "") {
  dd4hep::xml::Strng_t key(attr);
  return x_det.hasAttr(key) ? x_det.attr<std::string>(key) : def;
}

std::unordered_set<std::string> parseCsvSet(const std::string& csv) {
  std::unordered_set<std::string> out;
  if (csv.empty()) return out;
  std::stringstream ss(csv);
  std::string item;
  while (std::getline(ss, item, ',')) {
    std::size_t a = item.find_first_not_of(" \t");
    std::size_t b = item.find_last_not_of(" \t");
    if (a != std::string::npos) {
      out.insert(item.substr(a, b - a + 1));
    }
  }
  return out;
}

dd4hep::Ref_t create_lepacy_sqlite_detector(dd4hep::Detector& description,
                                            dd4hep::xml::Handle_t e,
                                            dd4hep::SensitiveDetector sens) {
  dd4hep::xml::DetElement x_det = e;
  std::string det_name = x_det.nameStr();
  int det_id = x_det.hasAttr(_U(id)) ? x_det.id() : 1;

  lepacy::LoadOptions lopts;
  lopts.db_path = expandEnvVars(getStringAttr(x_det, "db"));
  lopts.experiment = getStringAttr(x_det, "experiment");
  lopts.tag = getStringAttr(x_det, "tag");
  std::string mode = getStringAttr(x_det, "mode");
  if (!mode.empty()) lopts.mode = mode;

  lepacy::BuildOptions bopts;
  bool dedup = parseBoolAttr(x_det, "deduplicate", true);
  bopts.deduplicate_solids = parseBoolAttr(x_det, "deduplicate_solids", dedup);
  bopts.deduplicate_volumes = parseBoolAttr(x_det, "deduplicate_volumes", dedup);
  bopts.load_fields = parseBoolAttr(x_det, "load_field", true);
  bopts.create_subsystem_vis = parseBoolAttr(x_det, "color_subsystems", true);
  bopts.promote_disjoint_mothers = parseBoolAttr(x_det, "promote_disjoint_mothers", true);
  bopts.unwrap_root = parseBoolAttr(x_det, "unwrap_root", false);
  bopts.subsystems = parseCsvSet(getStringAttr(x_det, "subsystems"));
  bopts.exclude_subsystems = parseCsvSet(getStringAttr(x_det, "exclude_subsystems"));
  bopts.sens = sens;
  bopts.sensitive_type_override = getStringAttr(x_det, "sensitive_type");
  bopts.verbose = parseBoolAttr(x_det, "verbose", true);

  return lepacy::buildGeometryFromSQLite(description, lopts, det_name, det_id, bopts);
}

}  // namespace

DECLARE_DETELEMENT(LepacySQLiteDetector, create_lepacy_sqlite_detector)
