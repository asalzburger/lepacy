# Contributing to LEPacy

Welcome to **LEPacy** (*LEP + Legacy*) — reviving the LEP detectors (ALEPH, DELPHI, L3, OPAL) in **DD4hep** and the modern Key4hep software ecosystem.

## Repository Structure

Each LEP experiment lives in its own top-level directory:

```text
lepacy/
├── AGENTS.md                        # Agent-readable copy of project rules & env notes
├── CONTRIBUTING.md                  # Contributor workflow & PR guidelines
├── docs/
│   └── tasks/                       # Provenance artifacts for repository-wide PRs
├── aleph/                           # ALEPH detector description & tasks
├── delphi/                          # DELPHI detector description & tasks
├── l3/                              # L3 detector description & tasks (when started)
└── opal/                            # OPAL detector description & tasks
```

## Branching & Pull Requests

1. **One task = one Pull Request.** Do not commit directly to `main`.
2. **Branch naming:**
   - Detector-specific tasks: `<detector>-<task>` (for example, `delphi-planning`, `delphi-cargo-parser`, `delphi-beampipe`).
   - Repository-wide tasks: `lepacy-<task>` (for example, `lepacy-rules`).
3. **Planning & sign-off:** Major detector efforts start with a planning PR (`<detector>-planning`) summarizing architecture, milestones, and validation criteria. Implementation PRs proceed after sign-off.

## Required Task / PR Provenance Artifact

Every PR must include a lightweight provenance record committed to the repository, named `pr<N>-<task>.md` so single-PR token usage and history can be found directly by PR number:

- **Path:** `<detector>/tasks/pr<N>-<task>.md` (e.g., `delphi/tasks/pr2-planning.md`) or `docs/tasks/pr<N>-<task>.md` for repository-wide PRs (e.g., `docs/tasks/pr1-rules.md`).
- **Required sections:**
  - **Task:** User prompt(s) (including follow-up review requests on the PR) and summary of conversation/decisions.
  - **Model used:** Human-readable AI model name (or `N/A (human)`).
  - **Tokens used:** Single-PR input tokens (with cache-read breakdown if applicable) and output tokens, updated on follow-up commits.
  - **Locally run software:** Local software stacks, versions, mounts, and commands executed.

### Artifact Template

```markdown
# Task Artifact: PR #<N> — <task>

- **PR:** #<N>
- **Branch:** `<detector>-<task>` (or `lepacy-<task>`)
- **Date:** YYYY-MM-DD
- **Detector / Scope:** `<detector>` (or `lepacy`)

## Task (Prompt & Conversation)
> Verbatim user prompt(s)

Concise summary of conversation context, exploration, and decisions.

## Model Used
- <Human-readable model name>

## Tokens Used (PR #<N>)
- **Single-PR input tokens:** <uncached> (+ <cache_read> cache read = <total> total)
- **Single-PR output tokens:** <output>
- **Breakdown / notes:** <initial commit + follow-up commits; source>

## Locally Run Software
- <tool / environment / version> — <brief description of usage>
```

## Data Hygiene

- Do not commit large binary database files from CVMFS/EOS (`DBgeom.dat`, `DBcalb.dat`, etc.) or build artifacts.
- Keep unit-test fixtures small, text-based, and reproducible.
