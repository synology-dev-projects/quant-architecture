---
id: ENH-007
title: Testing Strategy Overhaul & CI/CD Placement Audit
category: enhancement
priority: P2
status: Staged
components:
  - quant-pwa
  - common-lib
  - cicd
  - harness-scripts
claimed_by: racha
claimed_branch: feat/ENH-007
claimed_at: "2026-12-25T08:16:34Z"
staged_sha: 6635696
staged_at: "2026-12-25T08:26:04Z"
created: 2026-12-25
---

# ENH-007: Testing Strategy Overhaul & CI/CD Placement Audit

## 1. Brain Dump / Goal
With the move to parallel git worktrees, per-task protocol state, and the rebase-and-retest Merge Queue (`scripts/merge_queue.py`), audit and revise the entire testing lifecycle to ensure:
- We are testing at the **right places** for how development is done now.
- Existing tests are **created properly** (isolated, deterministic, fast, meaningful assertions—no brittle/redundant mocks or missing edge cases).
- Clear standard for **how tests are authored for new features** (unit vs contract vs DOM/UI vs integration).
- Clear standard for **when tests run** and whether each tier sits in the **right spot in the CI/CD pipeline**:
  - Worktree inner loop (targeted repro / slice unit test)
  - `pre-commit` (fast static checks + affected unit tests only?)
  - `scripts/merge_queue.py` (combined offline suite after rebase)
  - GitHub Actions CI (`develop2` vs `master`)
  - Synology staging `:8096` smoke / live verification

## 2. Key Questions to Audit When Picked Up
- Which tests currently live in the wrong layer or run redundantly across `pre-commit`, `merge_queue.py`, and CI?
- Are frontend DOM tests and `audit_layout.js` covering real regressions or mostly static checks?
- How should feature tests be structured alongside vertical slices (mirroring backend routers & frontend `tabs/<slice>/`)?
- Where should integration / live-DB / IBKR smoke tests run without slowing down parallel worktree loops?
- Note from 2026-12-25: `quant-pwa/gateway/.venv` is absent locally on this machine, so local `merge_queue.py` falls back to global Python unless a venv is provisioned or tests run in container/CI.
