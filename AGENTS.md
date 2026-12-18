# LEPacy Agent & Repository Rules

This file defines mandatory workflow, layout, and provenance rules for all contributors and AI coding agents working in the `lepacy` repository.

## 1. Repository Layout

- Each LEP detector lives in its own top-level directory:
  - `aleph/`
  - `delphi/`
  - `l3/`
  - `opal/`
- Repository-wide governance, shared documentation, and shared tooling live at the repository root (`docs/`, `.github/`, etc.).
- Detector-specific code, geometry descriptions, scripts, plans, and task artifacts must stay inside their respective `<detector>/` directory.

## 2. Branching & Pull Request Workflow

- **Never commit directly to `main`.**
- **Every new task is a new Pull Request.**
- **Branch naming convention:**
  - Detector tasks: `<detector>-<task>` (e.g., `delphi-planning`, `delphi-cargo-parser`, `delphi-beampipe`).
  - Repository-wide tasks: `lepacy-<task>` (e.g., `lepacy-rules`).
- **Planning & sign-off:** Planning PRs (e.g., `<detector>-planning`) must be reviewed and signed off before downstream implementation PRs begin unless the user explicitly directs otherwise.
- Keep each PR focused on a single well-scoped task so review, rollback, and provenance tracking remain straightforward.

## 3. Mandatory Task / PR Provenance Artifact

Every task/PR **must** include a small Markdown artifact committed with the PR, named with its Pull Request number so single-PR token usage can be located and audited directly:

- **Naming & Location:**
  - Detector tasks: `<detector>/tasks/pr<N>-<task>.md` (e.g., `delphi/tasks/pr2-planning.md`, `delphi/tasks/pr3-scaffold.md`).
  - Repository-wide tasks: `docs/tasks/pr<N>-<task>.md` (e.g., `docs/tasks/pr1-rules.md`).
  - Determine `<N>` from the next PR number (`gh pr list --state all`) or rename immediately after PR creation if GitHub assigns a different number.
- **Required fields:**
  1. **Task:** The verbatim user prompt(s) (including follow-up review prompts on the same PR) and a concise summary of the conversation, findings, and decisions leading to the PR.
  2. **Model used:** Human-readable name of the AI model(s) used (or `N/A (human)` for purely manual PRs).
  3. **Tokens used:** Single-PR input tokens (with uncached + cache-read breakdown when available) and output tokens consumed for that PR (updated whenever follow-up commits are made on the PR).
     - For Antigravity sessions, exact counts can be summed from `PLANNER_RESPONSE` entries (`input_tokens`, `cache_read_tokens`, `output_tokens`) in the conversation's `transcript.jsonl`.
     - Clearly list the single-PR total as the primary metric (and optionally note cumulative session context if multiple PRs share a session).
  4. **Locally run software:** All local software environments, versions, datasets/mounts, and commands executed during the task (e.g., Spack DD4hep version, CVMFS repositories, Python/CMake/Git/GitHub CLI).

Link the task artifact from the Pull Request description using `.github/PULL_REQUEST_TEMPLATE.md`.

## 4. Local Development Environment Notes (macOS Reference)

- **DD4hep / EDM4hep / ROOT / Geant4 (local Spack environment):**
  ```bash
  source /Users/salzburg/Documents/work/externals/spack/share/spack/setup-env.sh
  spack env activate /Users/salzburg/Documents/work/externals/ci-dependencies
  ```
  - Includes `dd4hep@1.38` (`+dddetectors+ddg4+ddrec+ddalign+ddcond+ddcad+dddigi+edm4hep+hepmc3+utilityapps+xercesc`), `edm4hep@1.2`, `podio@1.9`, `root@6.40.04` (`~opengl`), `geant4@11.4.3` (`~data`), `actsvg@0.4.57`.
  - Because local ROOT/DD4hep is built headless (`~opengl`, `~ddeve`), prefer `checkGeometry`, `checkOverlaps`, `materialScan`, `geoConverter`, and `actsvg` for local verification and visualization.
- **DELPHI reference stack & database:**
  - Mounted at `/cvmfs/delphi.cern.ch` (contains `condition-data/DBgeom.dat`, `docs/ddb/`, `releases/darwin-15-arm64/latest/`, and frozen CARGO ASCII snapshots in `simana/<release>/dat/`).
- **Never commit large binary database files** (e.g., `DBgeom.dat`, `DBcalb.dat`, ROOT event files) into git; read them from CVMFS or store small reproducible excerpts/fixtures for unit tests.
