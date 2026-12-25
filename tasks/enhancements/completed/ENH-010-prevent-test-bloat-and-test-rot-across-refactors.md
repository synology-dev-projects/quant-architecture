---
id: ENH-010
title: Prevent Test Bloat and Test Rot Across Refactors & Removals
category: enhancement
priority: P2
status: Completed
components:
  - quant-pwa
  - common-lib
  - harness-scripts
  - cicd
staged_sha: 6f226de
staged_at: "2026-12-25T09:55:39Z"
completed_release: v1.3.7
completed_at: 2026-12-25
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

## Concrete Audit Findings (2026-12-25)
- **`test_reproduce_*` sprawl (~49% of gateway tests):** 38 of 78 files in `quant-pwa/gateway/tests/` and 8 of 35 in `common-lib/tests/` are standalone `test_reproduce_*.py` files (e.g., 6 separate cockpit repro files on top of `test_cockpit_router.py` and `test_cockpit_ibkr_tab.py`).
- **8 dead frontend repro scripts:** `quant-pwa/frontend/tests/run_all.js` skips all 8 `*repro*.js` files by default (`LEGACY_REPRO_PATTERN`), leaving them rotting with zero regression coverage.
- **4 stray duplicate test files in `quant-pwa/tests/`:** `audit_layout.js`, `test_macro_view.js`, `test_dynamic_pipelines.js`, and `test_reproduce_version_incrementation.py` duplicate `frontend/tests/` or sit outside the canonical runners.
- **CI teardown ordering hazard (`quant-pwa/.github/workflows/deploy.yml` Stage 3):** Runs `docker rm -f` and `docker compose down` *before* `docker compose build` and containerized `pytest`, so a test failure kills live containers without triggering Stage 4's rollback helper.
- **Local-vs-CI parity gap:** Missing local `quant-pwa/gateway/.venv` prevents `scripts/merge_queue.py` from running the 78 `fastapi` gateway tests locally before landing on `develop2`.
- **Coverage blind spots:** Zero real browser E2E smoke check on `:8096`; thin pipeline test counts (`economic-events-pipeline`: 1, `market-confluence-pipeline`: 2); no cross-repo `common-lib` → `quant-pwa` contract gate.

## Prioritized Remediation Order
1. **Fix `deploy.yml` Stage 3 ordering:** Build image and run containerized `pytest` *before* tearing down running containers.
2. **Fold & prune:** Fold the 38 gateway + 8 `common-lib` `test_reproduce_*` files into owning slice test files, and graduate or delete the 8 skipped `frontend/tests/*repro*.js` + 4 stray `quant-pwa/tests/*` files.
3. **Restore local gateway test parity:** Provision `quant-pwa/gateway/.venv` (or containerized runner option in `merge_queue.py`).
4. **Add 1 live staging E2E smoke probe** on `:8096` (login → `/api/health` → Cockpit data + 0 console errors).

## Stage 3 CI Speedup Plan (Cut 6+ min → ~30–60s Safely)
1. **Preserve Docker layer cache:** Replace `rm -rf` + `cp -r` + `chmod -R` in `quant-pwa/.github/workflows/deploy.yml` Stage 2 with `rsync -a --delete`, and add BuildKit pip cache mount (`RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt` or `uv pip install --system`) in `quant-pwa/gateway/Dockerfile`.
2. **Add `.dockerignore`** in `quant-pwa/gateway/` and `quant-pwa/frontend/` to exclude `__pycache__/`, `.pytest_cache/`, `evaluation_reports/`, and `frontend/tests/` from build contexts.
3. **Parallel & change-scoped builds:** Use `docker compose build --parallel` and skip rebuilding `quant-gateway` + container `pytest` on frontend-only commits (Stage 1 already runs `frontend/tests/run_all.js`).
4. **Faster container `pytest`:** Mark git/host harness tests (`test_parallel_protocol_and_merge_queue.py`, `test_task_manager_and_purpose_gate.py`) with `@pytest.mark.host_only` (already excluded by `-m "not integration and not host_only"`), and evaluate `pytest-xdist` (`-n 2`, RAM-bounded for Synology NAS).
