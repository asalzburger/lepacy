## Summary
<!-- Briefly describe what this PR does and why. -->

## Task Provenance Artifact
- **Artifact path:** `<!-- e.g. experiments/delphi/tasks/pr2-planning.md or docs/tasks/pr1-rules.md -->`
- **Model used:** `<!-- e.g. Gemini 4 Neon (High) -->`
- **Single-PR tokens used:** `<!-- Input + Output tokens for this PR (see artifact for full breakdown) -->`
- **Locally run software:** `<!-- e.g. DD4hep 1.38 (Spack), Python 3.14, /cvmfs/delphi.cern.ch -->`

## Checklist
- [ ] Branch follows `<detector>-<task>` (or `lepacy-<task>` for repo-wide tasks)
- [ ] Detector files live under their own `experiments/<detector>/` directory
- [ ] Task provenance artifact (`pr<N>-<task>.md`) is committed and includes prompt/conversation, model, single-PR tokens, and locally run software
- [ ] Local checks / validation run and documented (where applicable)
