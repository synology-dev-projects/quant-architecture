# Quant PWA Ideas Scratchpad

Unstructured brain-dump space for rough feature ideas, refactors, and tooling thoughts. Promote solid items into `tasks/features/active/` or `tasks/enhancements/active/` and link in `BOARD.md`.

---

## Harness & Architecture
- See [ENH-006](enhancements/active/ENH-006-architecture-lint-and-ratchet.md) for the anti-bloat ratchet, god-file baseline, and module boundary lint rules.
- See [ENH-007](enhancements/active/ENH-007-testing-strategy-and-cicd-placement.md) for the testing strategy overhaul & CI/CD placement audit (aligned with parallel worktrees + merge queue).
- See [ENH-008](enhancements/active/ENH-008-task-lifecycle-automation-and-purpose-gate.md) for automated multi-task claim/status tracking + mandatory "Judge My Purpose" intake gate.
- See [ENH-009](enhancements/active/ENH-009-project-wide-architecture-pattern-naming-model-p.md) for project-wide module separation, naming conventions, and required process/model contracts (best paired with `ENH-006`).
- See [ENH-010](enhancements/active/ENH-010-prevent-test-bloat-and-test-rot-across-refactors.md) for preventing test bloat & test rot when adding, moving, or removing features (pairs with `ENH-007`).

## PWA Feature Ideas
- See [FEAT-004](features/active/FEAT-004-proprietary-quant-levels-model.md) — reverse-engineer TE quant levels into our own in-house model using TimescaleDB + IBKR data.
