# Session Handoff: ENH-007 & ENH-010 Production Release (`v1.3.7`)

## 1. Ground Truth & State Vector
- **Workspace Root**: `C:\Users\racha\OneDrive\Documents\Quant System`
- **Active Branch**: `master` & `develop2` synchronized (`quant-pwa` `05228da`, `common-lib` `b654b36`)
- **Released Together (`v1.3.7`)**: `ENH-005`, `ENH-006`, `ENH-007`, `ENH-010`
- **Production CI Verification**:
  - `common-lib` `master`: `b654b36` — run `51766636885` **SUCCESS**
  - `quant-pwa` `master` (`v1.3.7`): `05228da` — run `51766632631` **SUCCESS** (Stages 1, 1.5, 2, 3, 4, 5 all green; ephemeral `develop2` containers torn down)
- **Protocol Graph State**: `IDLE` (both `ENH-005` and `ENH-010` reset cleanly; `ENH-007` landed & cleaned)
- **Fleet Version Parity**: `v1.3.7` (`quant-pwa/version.json` + `gateway/version.json` synchronized)
- **Deployment Ports**: Production `:8095` (`https://richquant.synology.me`) | Staging `:8096` | IBKR Gateway `:4001`
- **Local Dev Toolchain Installed**: Node.js `v26.15.1` (`arm64`) at `C:\Program Files\nodejs\node.exe` + `quant-pwa/gateway/.venv` (pure-Python `psycopg>=3.1.0`, `fastapi`, `scipy`, `ib_async`, `pytz`)

## 2. Pinned Working Set
### Target Files Modified / Created
- `quant-pwa/.github/workflows/deploy.yml` - Stage 1 stray guard + 26/26 JS, Stage 2 `rsync`, Stage 3 zero-teardown `--parallel` BuildKit + 303/303 pytest
- `quant-pwa/gateway/Dockerfile`, `quant-pwa/gateway/.dockerignore`, `quant-pwa/frontend/.dockerignore` - BuildKit pip cache mount & lean build contexts
- `quant-pwa/frontend/tests/run_all.js` - Auto-discovers all 26/26 JS suites (no hardcoded list, no skipped repros)
- `common-lib/.github/workflows/deploy.yml`, `common-lib/pytest.ini`, `common-lib/requirements.in`, `common-lib/requirements.txt` - Fail-closed Step 5.5 pytest post-venv + `scipy`, `ib-async`, `pytz`
- `scripts/test_hygiene_audit.py` - Fail-closed on stray/duplicate/dead imports; warn-only on stale shim patches & repro counts
- `scripts/install_all_hooks.py`, `scripts/merge_queue.py`, `scripts/agent_test_runner.py` - Dynamic workspace paths, Tier 1 fast pre-commit, `run_all.js` + hygiene gate
- `quant-architecture/docs/TESTING_STRATEGY.md` - Canonical 5-tier testing standard & Stage 3 safety/speedup invariants

### Reference Contracts (Read-Only Authority)
- `quant-architecture/system-map.yaml` - Canonical repos, routes, tables, and invariants
- `quant-architecture/tasks/BOARD.md` - Active backlog (newly logged: `BUG-013` P2, `ENH-011` P3)

## 3. Computational Sensors (Verification Commands)
- **Root Harness Suite**: `python -m pytest tests/test_test_hygiene_audit.py tests/test_testing_strategy_and_ci_placement.py -q --tb=short` -> `PASS` (11/11)
- **Frontend Suite (26/26)**: `Push-Location quant-pwa\frontend; & "C:\Program Files\nodejs\node.exe" tests/run_all.js; Pop-Location` -> `PASS` (26/26 in 12.64s)
- **Gateway Offline Suite (303/303)**: `Push-Location quant-pwa\gateway; & ".\.venv\Scripts\python.exe" -m pytest tests -m "not integration and not host_only" -q --tb=short; Pop-Location` -> `PASS` (303 passed, 59.56s in Docker CI)
- **Test Hygiene Audit**: `python scripts/test_hygiene_audit.py --repo quant-pwa` -> `PASS` (0 errors; 7 advisory `STALE_PATCH` warnings)
- **Secret Audit**: `python scripts/check_secrets.py --all` -> `PASS` (0 critical secrets)

## 4. Negative Knowledge (What Failed & Why)
- **`psycopg[binary]` on Windows ARM64**: No prebuilt wheel available -> use pure-Python `psycopg>=3.1.0` in local `.venv` (mocked DB tests pass; Docker uses x86_64 wheels).
- **Windows Store `python3` alias stub**: Pre-commit hook calling `python3` hits Microsoft Store stub in PowerShell -> use `python` locally until alias is disabled.
- **Stage 1.5 single-runner deadlock (`BUG-013`)**: Pushing `quant-pwa master` 1s before `common-lib master` deadlocks the single Synology runner (`quant-pwa` holds runner waiting for `queued` `common-lib`). Always push `common-lib` first or fix Stage 1.5 per `BUG-013`.
- **Orphaned `quant-pwa/gateway/version.json`**: Was stuck at `v1.1.20` and shadowed root `version.json` in `config.py`. Keep both synced when bumping versions.
- **3 slow cockpit tests (78s → 5.4s)**: Un-mocked IBKR Gateway connect timeouts (`clientId 42..46` × 5s each) accounted for 76% of runtime; now mocked in `6f226de`.

## 5. Cold-Start Execution Sequence
1. **Sync Workspace**: Run `python scripts/sync_workspace.py pull` to confirm clean synced state across repos.
2. **Pick Next Ticket from `BOARD.md`**: Highest-priority new defect is **`BUG-013`** (P2: fix Stage 1.5 single-runner deadlock in `quant-pwa/.github/workflows/deploy.yml`). Other active items: `ENH-009` (P2), `ENH-011` (P3: retire CBOE fallback), `ENH-002` (P3), `FEAT-001` (P3), `FEAT-004` (P3), `BUG-001` (P4).
3. **Run Baseline Sensor**: Start the selected task with `python scripts/protocol_graph.py --task <ID> start --type <bug|feature> --name "<slug>"`.

## 6. 1-Sentence Resume Prompt
> "Review `HANDOFF.md` and `quant-architecture/tasks/BOARD.md`, confirm workspace sync, and start `BUG-013` (Stage 1.5 single-runner deadlock in `quant-pwa/.github/workflows/deploy.yml`)."
