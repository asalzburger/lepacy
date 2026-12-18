# Task Artifact: PR #6 — cmake

- **PR:** #6
- **Branch:** `lepacy-cmake`
- **Date:** 2026-12-18
- **Detector / Scope:** `lepacy` (root `CMakeLists.txt`, `cmake/`, `common/dd4hep/CMakeLists.txt`, `README.md`)

## Task (Prompt & Conversation)

### Verbatim User Prompts
> The repository needs a CMakeLists.txt I suppose ?

> Yes, please, make a top level CMakeLists.txt

> Continue with the CMakeList, but also deploy a setup script that sets the runtime for DD4hep correctly.

### Follow-up Prompt (Getting Started Recipe)
> Write the recipe into the README.md to get started.

### Conversation Summary & Decisions
- Added a top-level `CMakeLists.txt` at the repository root providing standard `cmake -S . -B build` configuration, unified Key4hep/DD4hep build-tree layout (`<build>/lib`, `<build>/bin`, setting `LIBRARY_OUTPUT_PATH` so `dd4hep_generate_rootmap` runs cleanly without `CMP0175` warnings), `LEPACY_BUILD_DD4HEP` and `LEPACY_BUILD_TESTING` options, automatic discovery of future `<detector>/CMakeLists.txt`, installation of compact XMLs/schema/Python tools into `share/LEPacy/`, and exported `LEPacyConfig.cmake` + `LEPacyTargets.cmake` (`LEPacy::LepacyDD4hepCore`, `LEPacy::LepacyDD4hep`).
- Implemented and deployed a bash/zsh-compatible runtime environment setup script `thislepacy.sh` (from `cmake/thislepacy.sh.in`) in both `<build>/thislepacy.sh` and the relocatable installed `<prefix>/bin/thislepacy.sh`:
  - Preserves and propagates `DD4hepINSTALL`, DD4hep's own `lib/` directory, and existing loader paths into `DD4HEP_LIBRARY_PATH` / `DYLD_LIBRARY_PATH` / `LD_LIBRARY_PATH` / `ROOT_LIBRARY_PATH` before prepending LEPacy's `lib/` directory — avoiding the classic macOS SIP + `DD4HEP_LIBRARY_PATH` pitfall where setting `DD4HEP_LIBRARY_PATH` without DD4hep's own `lib/` hides built-in DD4hep plugins like `DD4hep_CompactLoader`.
  - Sets `LEPACY_ROOT`, `LEPACY_COMPACT_DIR`, `LEPACY_DELPHI_COMPACT`, `PATH`, `CMAKE_PREFIX_PATH`, `ROOT_INCLUDE_PATH`, and `PYTHONPATH`.
- Added CTest integration (`lepacy_python_common`, `lepacy_python_delphi`, and `lepacy_dd4hep_mini_e2e` via `cmake/run_dd4hep_smoke.py` running `cargo2db` → `lepacy_dd4hep_check` → `source thislepacy.sh && geoPluginRun -input delphi/compact/DELPHI.xml -plugin DD4hep_DetectorCheck`).
- Updated `common/dd4hep/CMakeLists.txt` (passing `NOINSTALL` to `dd4hep_add_plugin` so `LepacyDD4hep` is installed once via `EXPORT LEPacyTargets` while `dd4hep_generate_rootmap` still installs `libLepacyDD4hep.components`) and expanded `README.md` with a complete step-by-step Getting Started Recipe (prerequisites, Key4hep/Spack env setup, CMake build/test/install, `thislepacy.sh` activation, DELPHI CARGO → SQLite conversion for both CVMFS and offline fixture, and DD4hep checks/benchmarks/`geoPluginRun`/`materialScan`).
- Verified:
  - Full root build + `ctest` (`3/3` passed in `1.20s`) + `cmake --install` with Spack `dd4hep@1.38`.
  - Installed `/tmp/lepacy_root_install/bin/thislepacy.sh` verified in **clean `bash` and `zsh` shells** (without activating Spack!) running `python3 -m lepacy_db`, `lepacy_dd4hep_check`, and `geoPluginRun -input "$LEPACY_DELPHI_COMPACT" -plugin DD4hep_DetectorCheck -name DELPHI -geometry -structure` on the full 59,122-node DELPHI SQLite DB (**0 errors**).
  - Python-only build `-DLEPACY_BUILD_DD4HEP=OFF` + `ctest` (`2/2` passed in `0.22s`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #6)
- **Single-PR input tokens:** 86,258 uncached (+ 11,123,801 cache read = 11,210,059 total input)
- **Single-PR output tokens:** 24,960

### Breakdown
| Stage | Steps | Uncached Input | Cache Read | Total Input | Output |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Initial PR #6 (`CMakeLists.txt`, `thislepacy.sh`, CTest, push & open) | 27 | 78,888 | 9,954,069 | 10,032,957 | 21,933 |
| Follow-up (`README.md` Getting Started Recipe) | 3 | 7,370 | 1,169,732 | 1,177,102 | 3,027 |
| **PR #6 Total (up to README follow-up commit)** | **30** | **86,258** | **11,123,801** | **11,210,059** | **24,960** |

- **Source:** Summed across 30 `PLANNER_RESPONSE` steps in the Antigravity session `transcript.jsonl` from the PR #6 prompt up to the follow-up README commit (excludes final commit/push steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `21.0.0.21000334`
- **Spack `ci-dependencies` environment:** `dd4hep@1.38`, `root@6.40.04`, `geant4@11.4.3`, `sqlite@3.54.1`, `nlohmann-json@3.12.0`, `cmake 4.4`:
  - `cmake -S . -B /tmp/lepacy_root_build -DCMAKE_INSTALL_PREFIX=/tmp/lepacy_root_install && cmake --build /tmp/lepacy_root_build -j 8 && ctest --test-dir /tmp/lepacy_root_build --output-on-failure && cmake --install /tmp/lepacy_root_build` (`3/3` passed)
  - Clean `bash` and `zsh` verification of `/tmp/lepacy_root_install/bin/thislepacy.sh` with `geoPluginRun` (`59,122` DELPHI elements, `0` errors) and `lepacy_dd4hep_check`
- **CMake (system/Homebrew Python 3.14.6):** `-DLEPACY_BUILD_DD4HEP=OFF` + `ctest` (`2/2` passed in `0.22s`)
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — PR creation
