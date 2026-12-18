#include "LepacyGeometryBuilder.h"

#include <DD4hep/DD4hepUnits.h>
#include <DD4hep/Detector.h>
#include <DD4hep/Fields.h>
#include <DD4hep/Printout.h>
#include <Parsers/Primitives.h>

#include <TGeoElement.h>
#include <TGeoManager.h>
#include <TGeoMaterial.h>
#include <TGeoMedium.h>
#include <TGeoNode.h>

#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <string>

namespace {

void printUsage(const char* prog) {
  std::cerr << "Usage: " << prog << " --db <path.sqlite> [options]\n"
            << "Options:\n"
            << "  --experiment <name>   Experiment name (e.g. delphi)\n"
            << "  --tag <tag>           Epoch tag (e.g. va0u_99)\n"
            << "  --mode <clean|raw>    Placement mode (default: clean)\n"
            << "  --subsystems <a,b>    Comma-separated subsystem filter\n"
            << "  --no-dedup            Disable structural solid & volume deduplication\n"
            << "  --check-overlaps      Run TGeoManager::CheckOverlaps after closing geometry\n"
            << "  --expect-bz <tesla>   Assert magnetic field Bz at origin matches expected Tesla\n"
            << "  --export-root <file>  Export closed TGeoManager to a ROOT file\n";
}

}  // namespace

int main(int argc, char** argv) {
  lepacy::LoadOptions lopts;
  lepacy::BuildOptions bopts;
  bopts.verbose = true;

  bool check_overlaps = false;
  bool has_expected_bz = false;
  double expected_bz = 0.0;
  std::string export_root;

  for (int i = 1; i < argc; ++i) {
    std::string arg = argv[i];
    auto nextArg = [&](const char* flag) -> std::string {
      if (i + 1 >= argc) {
        std::cerr << "Missing value for " << flag << "\n";
        std::exit(2);
      }
      return argv[++i];
    };
    if (arg == "--db") {
      lopts.db_path = nextArg("--db");
    } else if (arg == "--experiment") {
      lopts.experiment = nextArg("--experiment");
    } else if (arg == "--tag") {
      lopts.tag = nextArg("--tag");
    } else if (arg == "--mode") {
      lopts.mode = nextArg("--mode");
    } else if (arg == "--subsystems") {
      std::stringstream ss(nextArg("--subsystems"));
      std::string item;
      while (std::getline(ss, item, ',')) {
        if (!item.empty()) lopts.subsystems.insert(item);
      }
    } else if (arg == "--no-dedup") {
      bopts.deduplicate_solids = false;
      bopts.deduplicate_volumes = false;
    } else if (arg == "--check-overlaps") {
      check_overlaps = true;
    } else if (arg == "--expect-bz") {
      has_expected_bz = true;
      expected_bz = std::stod(nextArg("--expect-bz"));
    } else if (arg == "--export-root") {
      export_root = nextArg("--export-root");
    } else if (arg == "-h" || arg == "--help") {
      printUsage(argv[0]);
      return 0;
    } else {
      std::cerr << "Unknown option: " << arg << "\n";
      printUsage(argv[0]);
      return 2;
    }
  }

  if (lopts.db_path.empty()) {
    printUsage(argv[0]);
    return 2;
  }

  dd4hep::setPrintLevel(dd4hep::WARNING);

  dd4hep::Detector& desc = dd4hep::Detector::getInstance();
  // Ensure baseline Air & Vacuum media exist when running standalone without materials.xml
  TGeoManager& init_mgr = desc.manager();
  if (auto* et = init_mgr.GetElementTable()) {
    if (!et->HasDefaultElements()) et->BuildDefaultElements();
  }
  if (!init_mgr.GetMedium("Air")) {
    auto* m_air = new TGeoMaterial("Air", 14.4, 7.2, 1.29e-3, 30050.0, 0.0);
    m_air->SetState(TGeoMaterial::kMatStateGas);
    new TGeoMedium("Air", 1, m_air);
  }
  if (!init_mgr.GetMedium("Vacuum")) {
    auto* m_vac = new TGeoMaterial("Vacuum", 1.008, 1.0, 1e-25);
    m_vac->SetState(TGeoMaterial::kMatStateGas);
    new TGeoMedium("Vacuum", 2, m_vac);
  }
  dd4hep::_toDictionary("world_side", "16000*mm");
  dd4hep::_toDictionary("world_x", "16000*mm");
  dd4hep::_toDictionary("world_y", "16000*mm");
  dd4hep::_toDictionary("world_z", "16000*mm");
  desc.init();

  lepacy::BuildStats stats;
  dd4hep::DetElement sdet =
      lepacy::buildGeometryFromSQLite(desc, lopts, "LEPDetector", 1, bopts, &stats);
  desc.add(sdet);

  auto t_close0 = std::chrono::steady_clock::now();
  desc.endDocument(true);
  auto t_close1 = std::chrono::steady_clock::now();
  double close_ms = std::chrono::duration<double, std::milli>(t_close1 - t_close0).count();

  TGeoManager& mgr = desc.manager();
  int tgeo_vols = mgr.GetListOfVolumes() ? mgr.GetListOfVolumes()->GetEntries() : 0;
  int tgeo_shapes = mgr.GetListOfShapes() ? mgr.GetListOfShapes()->GetEntries() : 0;
  int tgeo_mats = mgr.GetListOfMaterials() ? mgr.GetListOfMaterials()->GetEntries() : 0;

  // Verify TGeo navigation at origin
  TGeoNode* node0 = mgr.FindNode(0.0, 0.0, 0.0);
  if (!node0) {
    std::cerr << "ERROR: TGeoManager::FindNode(0,0,0) returned nullptr\n";
    return 1;
  }

  // Verify magnetic field if requested
  double origin_pos[3] = {0.0, 0.0, 0.0};
  double b_origin[3] = {0.0, 0.0, 0.0};
  desc.field().magneticField(origin_pos, b_origin);
  double bz_t = b_origin[2] / dd4hep::tesla;

  std::cout << "LEPacy DD4hep Check Summary\n"
            << "  SQLite load:        " << stats.load_time_ms << " ms\n"
            << "  DD4hep build:       " << stats.build_time_ms << " ms\n"
            << "  TGeo close/voxelize:" << close_ms << " ms\n"
            << "  Materials:          " << stats.db_materials << " DB -> " << stats.created_materials
            << " created (TGeo total: " << tgeo_mats << ")\n"
            << "  Solids:             " << stats.db_solids << " DB -> " << stats.unique_solids << " unique ("
            << stats.reused_solids << " deduplicated, TGeo total: " << tgeo_shapes << ")\n"
            << "  Volumes:            " << stats.db_logical_volumes << " DB -> " << stats.unique_volumes
            << " unique (" << stats.reused_volumes << " deduplicated, " << stats.empty_assemblies_skipped
            << " empty asm skipped, TGeo total: " << tgeo_vols << ")\n"
            << "  Placements:         " << stats.total_placements << " (identity=" << stats.identity_placements
            << ", trans=" << stats.translation_placements << ", rot=" << stats.rotation_placements
            << ", gen=" << stats.general_placements << ")\n"
            << "  Origin node:        " << mgr.GetPath() << "\n"
            << "  B(0,0,0):           (" << (b_origin[0] / dd4hep::tesla) << ", "
            << (b_origin[1] / dd4hep::tesla) << ", " << bz_t << ") T\n";

  if (has_expected_bz && std::abs(bz_t - expected_bz) > 1e-4) {
    std::cerr << "ERROR: Expected Bz=" << expected_bz << " T at origin, got " << bz_t << " T\n";
    return 1;
  }

  if (check_overlaps) {
    auto t_ov0 = std::chrono::steady_clock::now();
    mgr.CheckOverlaps(0.1 * dd4hep::mm);
    auto t_ov1 = std::chrono::steady_clock::now();
    int n_ov = mgr.GetListOfOverlaps() ? mgr.GetListOfOverlaps()->GetEntries() : 0;
    std::cout << "  Overlaps (>0.1 mm): " << n_ov << " (checked in "
              << std::chrono::duration<double, std::milli>(t_ov1 - t_ov0).count() << " ms)\n";
  }

  if (!export_root.empty()) {
    mgr.Export(export_root.c_str());
    std::cout << "  Exported TGeo to:   " << export_root << "\n";
  }

  dd4hep::Detector::destroyInstance();
  return 0;
}
