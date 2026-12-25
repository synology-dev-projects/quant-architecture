# Quant System Testing Strategy & CI/CD Placement Standard

> **Canonical Authority (`ENH-007`)** — Single source of truth for where tests live, how they are marked, and which pipeline stage runs them.

## 1. The 5-Tier Testing Lifecycle

| Tier | Execution Site | What Runs | Latency SLA | On Failure |
| :--- | :--- | :--- | :---: | :--- |
| **Tier 0: Inner Loop** | Task worktree (`.worktrees/<repo>/<task>`) | Targeted slice: `pytest <file>` or `node frontend/tests/run_all.js --files <file>` | `< 2s` | Fix in worktree |
| **Tier 1: Fast Pre-Commit** | Local `.git/hooks/pre-commit` (`scripts/install_all_hooks.py`) | Secret scan (`check_secrets.py`), version parity (`bump_version.py --check`), changed-slice pytest / JS tests only. Gracefully skips JS if `node` is absent locally. | `< 3s` | Block commit |
| **Tier 2: Merge Queue Gate** | `scripts/merge_queue.py` (post-rebase, pre-squash) | Full offline unit suite (`pytest -m "not integration"`), auto-discovered `frontend/tests/run_all.js` (when `frontend/` touched), version parity check. | `< 15s` | Abort landing; target branch untouched |
| **Tier 3: CI Build & Container Gate** | GitHub Actions (`develop2` & `master`) | **`quant-pwa`**: Stage 1 `run_all.js` (all auto-discovered DOM/layout suites) + Stage 3 full containerized `pytest tests/ -m "not integration and not host_only"`.<br>**`common-lib`**: Step 5.5 fail-closed `.venv/bin/python -m pytest tests/ -m "not integration"` (runs *after* `.venv` creation). | `< 60s` | Block deployment |
| **Tier 4: Live Smoke & Visual Check** | GitHub Actions Stage 4 (`:8096` / `:8095`) | Live `/api/health` version/build/environment contract + 16-endpoint `scripts/smoke_test.py` + manual Chrome DevTools check on `:8096`. | `< 30s` | Auto-rollback + ntfy alert |

## 2. Pytest Marker Taxonomy

Registered in `quant-pwa/pytest.ini`, `quant-pwa/gateway/pytest.ini`, and `common-lib/pytest.ini`:

- **`unit`** (default): Deterministic offline tests using mocks/fixtures; zero network, DB, or IBKR dependencies.
- **`integration`**: Live DB, IBKR Gateway (`:4001`), or external scraper probes. Excluded by default via `addopts = -m "not integration"`.
- **`host_only`**: Workspace-harness tests that import root `scripts/` (`protocol_graph.py`, `merge_queue.py`, `task_manager.py`) or sibling repos. Excluded inside Docker Stage 3 CI (`-m "not integration and not host_only"`), still executed on host and in `merge_queue.py`.

## 3. Frontend Test Auto-Discovery

- `quant-pwa/frontend/tests/run_all.js` dynamically discovers every file matching `^(test_.*|audit_layout)\.js$` in `frontend/tests/` (sorted deterministically, excluding `run_all.js`).
- Never maintain hardcoded test file lists in `run_all.js`, `deploy.yml`, `agent_test_runner.py`, or `install_all_hooks.py`.
- Use `--files a.js,b.js` for targeted Tier 0 / Tier 1 runs.

## 4. Test Authoring Rules for New Features & Bugs

1. **Bug fixes** require a failing reproduction test (`test_reproduce_<issue>.py` or `.js`) verified RED before editing source code, then GREEN after the fix.
2. **Backend slices** mirror `gateway/app/<domain>/` inside `gateway/tests/test_<domain>_*.py` and stay deterministic (`-m "not integration"`).
3. **Frontend slices** add `frontend/tests/test_<slice>.js` (auto-picked up by `run_all.js`).
4. **Root harness scripts** belong in root `tests/test_<script>.py`.
5. **No silent skips in CI**: CI test gates must run *after* virtualenv creation and exit non-zero on failure.

## 5. Test Hygiene, Anti-Rot & Stage 3 Safety Invariants (`ENH-010`)

- **Single canonical test roots**: `frontend/tests/` (JS DOM/layout, all auto-discovered by `run_all.js` with zero skipped legacy repros), `gateway/tests/` (FastAPI backend), and root `tests/` (harness scripts). Never drop stray duplicates into `quant-pwa/tests/`.
- **Automated Hygiene Audit (`scripts/test_hygiene_audit.py`)**:
  - **Fail-closed:** stray test files, duplicate filenames, dead `from app.<missing>` imports, and dead relative JS imports.
  - **Warn-only (advisory):** stale shim `patch("app.engine.service.*")` targets and `test_reproduce_*` sprawl counts.
- **Stage 3 CI Zero-Teardown Invariant**: `deploy.yml` Stage 3 builds Docker images (`--parallel` + BuildKit pip cache + `.dockerignore` + Stage 2 `rsync`) and runs containerized `pytest` **before** Stage 4 tears down live containers, so a failed build/test never takes down staging or production. Frontend-only commits skip gateway rebuild/pytest because Stage 1 already runs the full JS suite.

