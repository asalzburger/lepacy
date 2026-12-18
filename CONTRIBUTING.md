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

Every PR must include a lightweight provenance record committed to the repository:

- **Path:** `<detector>/tasks/<branch-name>.md` (or `docs/tasks/<branch-name>.md` for repository-wide PRs).
- **Required sections:**
  - **Task:** User prompt(s) and summary of conversation/decisions.
  - **Model used:** Human-readable AI model name (or `N/A (human)`).
  - **Tokens used:** Input tokens (with cache-read breakdown if applicable) and output tokens.
  - **Locally run software:** Local software stacks, versions, mounts, and commands executed.

### Artifact Template

```markdown
# Task Artifact: <branch-name>

- **PR / Branch:** `<branch-name>`
- **Date:** YYYY-MM-DD
- **Detector / Scope:** `<detector>` (or `lepacy`)

## Task (Prompt & Conversation)
> Verbatim user prompt(s)

Concise summary of conversation context, exploration, and decisions.

## Model Used
- <Human-readable model name>

## Tokens Used
- **Input tokens:** <uncached> (+ <cache_read> cache read = <total> total)
- **Output tokens:** <output>
- **Scope note:** <per-task / cumulative session note>

## Locally Run Software
- <tool / environment / version> — <brief description of usage>
```

## Data Hygiene

- Do not commit large binary database files from CVMFS/EOS (`DBgeom.dat`, `DBcalb.dat`, etc.) or build artifacts.
- Keep unit-test fixtures small, text-based, and reproducible.
