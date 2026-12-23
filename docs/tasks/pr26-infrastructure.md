# Task Artifact: PR #26 — infrastructure

- **PR:** #26
- **Branch:** `lepacy-infrastructure`
- **Date:** 2026-12-23
- **Detector / Scope:** `lepacy` (repo-wide directory restructure, `extern/nodehammer` submodule, `common/display/` & `lepacy_display`, per-experiment display styles, CMake/CTest/CI/docs)

## Task (Prompt & Conversation)

### Verbatim User Prompt
> I need an infrastructure PR, please add accounting, etc.
>
> A new directory structure
>
> `common`, `experiments`, `validation`, `extern`
>
> in `experiments`:
> - `aleph`, `opal`, `delphi`, `l3` (shift current content)
>
> in `common` (shift current content)
>
> in `validation` (shift current content)
>
> in `extern` (git submodule of nodehammer)
>
> Then, shift everything accordingly that the nodehammer displays become (+styles) part of the project.
>
> Make sure everything runs and all the documentation is up2date

### Clarifying Decisions (User Responses)
1. **`extern/nodehammer` submodule source:** Upstream `https://github.com/paulgessinger/nodehammer.git` tracking `main` (pinned at `63ef906`).
2. **Display assets in git:** Source-only — commit the shared converter/packaging tooling (`common/python/lepacy_display/`, `common/display/`) and per-experiment TOML styles (`experiments/<exp>/display/<exp>.toml`), generating `.nhb.zst` and `.nhproj` binaries on demand.

### Conversation Summary & Decisions
- Created branch `lepacy-infrastructure` from `main` (`82634c6`) and reorganized the repository into the four top-level pillars (`common/`, `experiments/`, `validation/`, `extern/`), shifting `aleph/`, `delphi/`, `l3/`, and `opal/` into `experiments/` via `git mv` to preserve git history.
- Added upstream `paulgessinger/nodehammer` (`main`, commit `63ef906`) as a git submodule at `extern/nodehammer/`.
- Integrated Nodehammer 3D display tooling and classic 4-detector LEP poster styles directly into the project:
  - Added zero-dependency Python package `common/python/lepacy_display/` (`lepacy-display` CLI entry point in `common/pyproject.toml` and `python3 -m lepacy_display`) supporting `convert` (SQLite → `.nhb.zst` / semantic `.json`), `pack` (auto-detecting the experiment from SQLite `epochs`, staging clean relative archive paths so `.nhproj` contains zero host path leaks), and `style`.
  - Added `common/display/lepacy_sqlite_to_nhb.py` (standalone CLI shim) and `common/display/README.md`.
  - Migrated all four Nodehammer style configurations into `experiments/{aleph,delphi,l3,opal}/display/{aleph,delphi,l3,opal}.toml`.
  - Added self-contained unit tests in `common/tests/test_lepacy_display.py` covering shape conversion, `det(R) = -1` reflection factoring, CLI export, and TOML parsing/validation for all four experiments.
- Updated `CMakeLists.txt`, `cmake/thislepacy.sh.in`, all four CTest DD4hep smoke drivers (`cmake/run_*dd4hep_smoke.py`), all four experiment unit-test path roots (`experiments/*/tests/test_*.py`), compact XML comments, and GitHub Actions (`.github/workflows/python-tests.yml`, `.github/PULL_REQUEST_TEMPLATE.md`).
  - Also fixed a latent `zsh` word-splitting bug in `cmake/thislepacy.sh.in` when populating `PYTHONPATH`, and exposed `LEPACY_EXPERIMENTS_DIR`, `LEPACY_<DET>_DISPLAY_STYLE`, and auto-discovered `NODEHAMMER_BIN` / `PATH` for built `extern/nodehammer`.
- Updated all repository documentation (`README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `common/README.md`, `common/display/README.md`, `experiments/{aleph,delphi,l3,opal}/{README.md,PLAN.md}`, `validation/PLAN.md`) and audited the repository to confirm zero stale top-level detector path references remain.
- Verified everything end-to-end:
  - Python-only build (`-DLEPACY_BUILD_DD4HEP=OFF`): `5/5` CTests passed (`1.46 s`).
  - Full Spack DD4hep build + `ctest` + `cmake --install`: `9/9` CTests passed (`5.51 s`), including all 4 DD4hep E2E smoke tests (`delphi`, `aleph`, `opal`, `l3`).
  - Verified installed `thislepacy.sh` in clean `bash` and `zsh` shells (`lepacy_db`, `lepacy_display`, `cargo2db`, `galeph2db`, `gopal2db`, `l3geo2db`).
  - Built `extern/nodehammer` (`0.3.0-106-g63ef906`), validated all 4 experiment styles via `nodehammer config validate -c ...` (`config: OK` for all 4), and packed + inspected `.nhproj` archives for all 4 real 1994 LEP1 SQLite databases (`aleph`, `delphi`, `l3`, `opal`).

## Model Used
- Gemini Neon (High)

## Tokens Used (PR #26)
- **Single-PR input tokens:** 259,149 uncached (+ 7,263,483 cache read = 7,522,632 total input)
- **Single-PR output tokens:** 64,171
- **Breakdown / notes:** Summed across 54 `PLANNER_RESPONSE` entries in `transcript.jsonl` from the initial prompt through verification right before committing and opening PR #26 (excludes the final commit/push/PR-creation turns).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)** with AppleClang `17.0.0.17000604`
- **Spack `ci-dependencies` environment (`/Users/salzburg/Documents/work/externals/ci-dependencies`):** `dd4hep@1.38`, `edm4hep@1.2`, `root@6.40.04`, `geant4@11.4.0`, `sqlite@3.51.2`, `nlohmann_json@3.12.0`, `cmake 4.2.3`, `python@3.14.3`:
  - `cmake -S . -B build -DCMAKE_INSTALL_PREFIX=/tmp/lepacy_infra_install && cmake --build build -j 8 && ctest --test-dir build --output-on-failure && cmake --install build` (`9/9` passed in `5.51 s`)
- **System / Homebrew toolchain:** `cmake 3.31.3`, `python3.14.7` / `python3.15.3` (`-DLEPACY_BUILD_DD4HEP=OFF`, `5/5` CTests passed in `1.46 s`), `bash` & `zsh` clean-shell verification of `thislepacy.sh`
- **Nodehammer (`extern/nodehammer`, `0.3.0-106-g63ef906`):** built via `conan 2.35.0` + `just 1.60.0` + `Ninja`; validated all 4 TOML styles (`nodehammer config validate -c ...`) and packed + inspected 1994 `.nhproj` archives for ALEPH, DELPHI, L3, and OPAL from `../databases/*.sqlite`
- **Git & GitHub CLI:** `git version 2.50.1 (Apple Git-155)`, `gh`
