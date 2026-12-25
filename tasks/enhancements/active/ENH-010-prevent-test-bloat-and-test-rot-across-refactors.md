---
id: ENH-010
title: Prevent Test Bloat and Test Rot Across Refactors & Removals
category: enhancement
priority: P2
status: Backlog
components:
  - quant-pwa
  - common-lib
  - harness-scripts
  - cicd
created: 2026-12-25
---

# ENH-010: Prevent Test Bloat and Test Rot Across Refactors & Removals

## Summary
Tests accumulate, drift, or become orphaned/brittle when features are added, moved, or removed—no ownership mapping, dead-test detector, or lifecycle rule ties tests to live modules.

## Ideas to Explore (When Picked Up)
1. **Colocate tests by vertical slice** (or enforce 1:1 mirror path) so moving/deleting a feature automatically moves/deletes its tests.
2. **Orphan / Dead-test audit script** (flag tests importing removed modules, testing deleted routes from `system-map.yaml`, or unexecuted/skipped >30 days).
3. **Repro-test hygiene rule:** Either fold tiny `test_reproduce_*.py` cases into the owning slice's canonical test file after shipping, or tag them with the owning module so deletions are obvious.
4. **Test-contract standard:** Assert **behavior/contracts** (inputs → outputs, status codes), not private helper names or internal call counts — cuts refactor breakage drastically.
5. **Slow/flake budget:** Enforce max per-test runtime and ban redundant duplicate assertions across unit vs integration vs CI.
