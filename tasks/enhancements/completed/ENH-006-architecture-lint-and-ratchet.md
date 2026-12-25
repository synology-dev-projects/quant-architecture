---
id: ENH-006
title: Architecture Lint Rules, Module Boundaries & Anti-Bloat Ratchet
category: enhancement
priority: P2
status: Completed
components:
  - quant-pwa
  - common-lib
  - harness-scripts
staged_sha: 81f1116
staged_at: "2026-12-25T08:25:06Z"
completed_release: v1.3.0
completed_at: 2026-12-25
created: 2026-12-25
---

# ENH-006: Architecture Lint Rules, Module Boundaries & Anti-Bloat Ratchet

## 1. Problem Statement
Currently neither `quant-pwa` nor `common-lib` configures static linters (`ruff`, `eslint`, `stylelint`) or file-size/complexity gates. `quant-pwa/.pre-commit-config.yaml` only runs tests and version parity. Without automated guardrails, parallel agent sessions can silently accumulate god files and cross-slice coupling.

## 2. Baseline Audit (2026-12-25)

| Lines | File | Layer |
| ---: | :--- | :--- |
| 1,586 | `quant-pwa/frontend/src/styles/levels.css` | CSS |
| 1,307 | `quant-pwa/frontend/src/tabs/levels_view.js` | Frontend JS |
| 1,160 | `quant-pwa/frontend/src/tabs/cockpit_view.js` | Frontend JS |
| 1,091 | `common-lib/common_lib/calculators/gexdex.py` | Python |
| 1,053 | `quant-pwa/frontend/src/tabs/flow_view.js` | Frontend JS |
| 1,038 | `quant-pwa/frontend/src/tabs/watchlist_view.js` | Frontend JS |
| 1,021 | `quant-pwa/frontend/src/styles/watchlist.css` | CSS |
| 881 | `quant-pwa/frontend/src/styles/flow.css` | CSS |
| 727 | `quant-pwa/frontend/src/components/quant_chart.js` | Frontend JS |
| 721 | `quant-pwa/frontend/src/components/settings_modal.js` | Frontend JS |
| 700 | `quant-pwa/gateway/app/engine/gexdex/tradingedge_provider.py` | Python |
| 680 | `common-lib/common_lib/flow/clustering.py` | Python |
| 675 | `quant-pwa/frontend/src/components/message_renderer.js` | Frontend JS |
| 658 | `quant-pwa/frontend/src/components/candlestick_chart.js` | Frontend JS |
| 639 | `common-lib/common_lib/extractors/ibkr_gexdex.py` | Python |
| 565 | `quant-pwa/frontend/src/styles/radar.css` | CSS |
| 564 | `quant-pwa/gateway/app/quant_levels/router.py` | Python |
| 531 | `common-lib/common_lib/connectors/postgres.py` | Python |
| 523 | `quant-pwa/gateway/app/engine/gexdex/ibkr_provider.py` | Python |
| 515 | `common-lib/common_lib/extractors/ibkr_options.py` | Python |

## 3. Proposed Design (Ratchet — No Big-Bang Rewrite)
1. **Hard caps for all new files:**
   - Python: max 400 lines/file, max 60 lines/function.
   - Frontend JS: max 400 lines/file (forces `tabs/<slice>/` sub-modules).
   - CSS: max 500 lines/file.
2. **Grandfathered ratchet (`.arch_baseline.json`):**
   - Snapshot current line counts for oversized files; existing files may stay the same or shrink, never grow.
3. **Static linters:**
   - Python: `ruff` (unused imports, dead code, complexity `C901`, formatting).
   - JS: `node --check` or `eslint` (syntax, unused vars, max-lines).
4. **Module boundary rules:**
   - Backend routers must not import other routers directly.
   - Frontend `tabs/*` must not import from another tab directly (share via `components/` or `services/`).
5. **Enforcement points:**
   - `pre-commit` hooks
   - `scripts/merge_queue.py` pre-flight check (blocks bloated parallel worktrees before landing on `develop2`)
   - GitHub Actions CI

## 4. Open Questions / Future Splitting Order
- Confirm exact line caps and whether to split `levels_view.js` / `levels.css` first as a template slice (`tabs/levels/{view,render,api}.js`).
- Decide whether `ruff` runs across all 7 pipeline repos or only `quant-pwa` + `common-lib` initially.
