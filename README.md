# LEPacy

**LEPacy** (*LEP + Legacy*) — reviving the LEP detectors (**A**LEPH, **D**ELPHI, **L**3, **O**PAL) in **DD4hep** and the modern Key4hep software ecosystem.

## Repository Layout

- `common/` — Shared canonical SQLite geometry schema (`common/schema/lepacy_db.sql`), Python API/validator (`lepacy_db`), and shared DD4hep modules
- `delphi/` — DELPHI detector revival (starting point)
- `aleph/` — ALEPH detector revival
- `opal/` — OPAL detector revival
- `l3/` — L3 detector revival (planned)

## Workflow & Governance

All tasks follow a PR-driven workflow with per-PR provenance tracking (task prompt/conversation, model used, token usage, and locally run software):

- Contributor guidelines: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- Agent rules & local environment notes: [`AGENTS.md`](AGENTS.md)
- Repository-wide task artifacts: [`docs/tasks/`](docs/tasks/)
