---
id: FEAT-004
title: Proprietary Quant Levels Model (Replace TradingEdge Dependency)
category: feature
priority: P3
status: Backlog
components:
  - common-lib
  - gexdex-snapshot-pipeline
  - quant-level-pipeline
  - quant-pwa
created: 2026-12-25
---

# FEAT-004: Proprietary Quant Levels Model (Replace TradingEdge Dependency)

## 1. Brain Dump / Goal
Reverse-engineer and build an in-house quantitative support/resistance / key-level model so the Quant System no longer depends on TradingEdge (TE) for daily quant levels.

## 2. Starting Assets Already in Repo
- Historical TE levels stored in TimescaleDB (`quant_lvl_data_te`) for ground-truth comparison and backtesting.
- Existing diagnostic script `scripts/diagnose_te_formulas.py`.
- Full IBKR option chain cache & historical OHLCV/VWAP bars (`ibkr_option_chain_cache`, `ibkr_historical_te`, `gexdex_snapshots`).
- Browser rule reminder (`AGENTS.md` #14): any Trading Edge comparison outside Unusual Option Flow and Quant LVL SPX must go through the browser.

## 3. Initial Exploration Steps (When Picked Up)
1. Pull aligned historical `(TE levels, IBKR spot/OHLCV, GEX/DEX snapshots, option chain OI/gamma walls)` dataset from TimescaleDB.
2. Analyze correlation & feature drivers (call/put walls, zero-gamma flip, max-pain, charm/vanna nodes, IV skew, prior-day high/low/VWAP, round-number magnets).
3. Fit/prototype a transparent baseline model and benchmark error (MAE / % within N points) against `quant_lvl_data_te` out-of-sample.
4. Run shadow mode side-by-side in Staging (`:8096`) before deprecating the TE scraper dependency.
