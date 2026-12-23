# Task Artifact: PR #27 — dd4hep-ci

- **PR:** #27
- **Branch:** `lepacy-dd4hep-ci`
- **Date:** 2026-12-23
- **Detector / Scope:** `lepacy` (`docker/dd4hep-ci.Dockerfile`, `.github/workflows/dd4hep-tests.yml`)

## Task (Prompt & Conversation)

### Verbatim User Prompts
> What would a minimal container need to test LEPAcy on ubuntu_latest (including DD4hep build) ?

> I think a github action would be great, is there a way we re-use the registry then and only re-build it when needed ?

> Yes, please make a PR branch and start working on it, the infrastructure PR is merged already

### Conversation Summary & Decisions
- Audited `CMakeLists.txt`, `common/dd4hep/CMakeLists.txt`, `common/pyproject.toml`, all four compact XMLs (`DELPHI.xml`, `ALEPH.xml`, `OPAL.xml`, `L3.xml`), and all four E2E smoke test runners (`cmake/run_*_dd4hep_smoke.py`) to determine the minimal Ubuntu container dependency set for building and testing LEPacy with DD4hep:
  - **Base image:** `rootproject/root:6.34.00-ubuntu24.04` (verified live on Docker Hub; includes Ubuntu 24.04, ROOT 6.34.00 in `/opt/root`, GCC 13, CMake, `libsqlite3-dev`, `nlohmann-json3-dev`, Python 3.12), avoiding a 30–60 min from-scratch ROOT compile.
  - **Minimal apt additions:** `ninja-build`, `libboost-dev`, `libxerces-c-dev`, `python3-pytest` (plus explicit listing of `build-essential`, `cmake`, `git`, `ca-certificates`, `python3`, `libsqlite3-dev`, `nlohmann-json3-dev`).
  - **Minimal headless DD4hep (`v01-39-01`):** Verified directly against `AIDASoft/DD4hep`'s `CMakeLists.txt`, `DDDetectors/CMakeLists.txt`, `UtilityApps/CMakeLists.txt`, and `DDRec/CMakeLists.txt`:
    - Mandatory packages (`GaudiPluginService`, `DDParsers`, `DDCore`) are built unconditionally by DD4hep.
    - Optional packages set via `-DDD4HEP_BUILD_PACKAGES="DDRec DDDetectors UtilityApps"` (`DDRec` is required by `DDDetectors` and `UtilityApps`; `DDDetectors` installs `${DD4hepINSTALL}/DDDetectors/compact/{elements,materials}.xml` included by all 4 compact XMLs; `UtilityApps` provides `geoPluginRun` and `materialScan`).
    - All heavy optional subsystems disabled (`Geant4/DDG4`, `EDM4hep`, `LCIO`, `HepMC3`, `GEAR`, `TBB`, `DDEve`, docs, examples, tests).
- Added [`docker/dd4hep-ci.Dockerfile`](../../docker/dd4hep-ci.Dockerfile) and [`.github/workflows/dd4hep-tests.yml`](../../.github/workflows/dd4hep-tests.yml):
  - **`prepare-image` job:** Computes `sha-<12-char sha256>` of `docker/dd4hep-ci.Dockerfile` and checks `ghcr.io/asalzburger/lepacy/dd4hep-ci:<tag>` via `docker manifest inspect`. When present (and `force_rebuild` is false), skips Docker build entirely and reuses the cached GHCR image (updating `:latest` on `main` via `docker buildx imagetools create`). When missing (or `force_rebuild: true` via `workflow_dispatch`), builds with BuildKit GitHub Actions cache (`type=gha`) and pushes to GHCR using `GITHUB_TOKEN` (`packages: write`). Handles fork PRs gracefully without failing on read-only tokens.
  - **`dd4hep-test` job:** Runs inside the selected GHCR container (passing `GITHUB_TOKEN` credentials so both private and public GHCR visibility work immediately), executes `cmake` + `Ninja` build, runs the full `ctest` suite (5 Python unit suites + 4 DD4hep E2E smoke tests), installs LEPacy, and verifies the relocatable `install/bin/thislepacy.sh` in a stripped `env -i` bash shell (`lepacy_db`, `lepacy_dd4hep_check`, and `geoPluginRun`).

## Model Used
- Gemini 4 Neon (High)

## Tokens Used (PR #27)
- **Single-PR input tokens:** 160,963 uncached (+ 3,140,280 cache read = 3,301,243 total input)
- **Single-PR output tokens:** 30,757

- **Source:** Summed across 41 `PLANNER_RESPONSE` steps in the Antigravity session `transcript.jsonl` up to writing this provenance artifact (excludes final commit/push/PR-creation steps).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Git:** branch creation (`lepacy-dd4hep-ci` from `main`), commit, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — queried `asalzburger/lepacy` PR list, inspected `AIDASoft/DD4hep@v01-39-01` CMake files and `root-project/root-docker` Ubuntu 24.04 Dockerfile, and opened PR #27
- **Ruby (`YAML.load_file`):** validated `.github/workflows/dd4hep-tests.yml` syntax
- **CTest (sandboxed Python subset):** verified `5/5` Python suites (`lepacy_python_{common,delphi,aleph,opal,l3}`) pass locally; full Linux DD4hep container build & 9/9 CTest verification executed in GitHub Actions on PR #27
