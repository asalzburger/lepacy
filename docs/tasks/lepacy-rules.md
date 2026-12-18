# Task Artifact: lepacy-rules

- **PR / Branch:** `lepacy-rules`
- **Date:** 2026-12-18
- **Detector / Scope:** `lepacy` (repository-wide)

## Task (Prompt & Conversation)

> There is already a delphi directory, this is where we start. Here are a few rules, which should be encoded and used for this project (if needed make memory files for furhter treatment).
>
> - detectors live in their own directories in the checked out lepacy repository
> - new tasks are new pull requests, the branches should be called <detector>-task
> - every task/PR should record in a small artifact:
>   - task (i.e. user prompt und conversion)
>   - model used
>   - input + output token used
>   - locally run software
>
> Make a initial PR that makes these rules explicit.
>
> Make a first task PR summarising the planning for the DELPHI -> DD4hep steps, it will then be signed off and

### Conversation Summary & Decisions
- Earlier in this session, the user established the **LEPacy** (*LEP + Legacy*) naming context, identified the local macOS ARM64 Spack environment (`/Users/salzburg/Documents/work/externals/ci-dependencies` with `dd4hep@1.38`, `edm4hep@1.2`, `root@6.40.04`, `geant4@11.4.3`, `actsvg@0.4.57`), and mounted `/cvmfs/delphi.cern.ch`.
- To encode the project rules for both human contributors and AI agents, this PR introduces:
  - `AGENTS.md` (auto-discovered workspace rules & local environment notes),
  - `CONTRIBUTING.md` (human-facing workflow, branching, and artifact template),
  - `.github/PULL_REQUEST_TEMPLATE.md` (PR checklist and provenance header),
  - an updated `README.md`, and
  - this provenance artifact (`docs/tasks/lepacy-rules.md`).
- Branch naming was standardized as `<detector>-<task>` for detector tasks and `lepacy-<task>` for repository-wide tasks.

## Model Used
- Gemini 4 Neon (High)

## Tokens Used
- **This task turn (up to commit):**
  - Input tokens: 33,051 uncached + 2,382,159 cache read = 2,415,210 total input
  - Output tokens: 11,620
- **Cumulative session (up to commit, 46 planner steps):**
  - Input tokens: 330,622 uncached + 5,580,297 cache read = 5,910,919 total input
  - Output tokens: 30,089
- **Source:** Summed from `PLANNER_RESPONSE` entries in the Antigravity session `transcript.jsonl` right before committing this PR (excludes the final commit/PR-creation step).

## Locally Run Software
- **macOS (Apple Silicon `arm64`)**
- **Git:** `git version 2.54.0 (Apple Git-157)` — branch creation, status/remote inspection, commits, push
- **GitHub CLI (`gh`):** `/opt/homebrew/bin/gh` — authentication check and PR creation
- **Python:** `Python 3.14.6` — transcript token extraction and DELPHI snapshot inspection
- **Local Spack environment inspected earlier in session:** `/Users/salzburg/Documents/work/externals/ci-dependencies` (`dd4hep@1.38`, `edm4hep@1.2`, `podio@1.9`, `root@6.40.04`, `geant4@11.4.3`, `actsvg@0.4.57`)
- **CVMFS mount inspected earlier in session:** `/cvmfs/delphi.cern.ch`
