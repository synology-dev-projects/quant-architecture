---
id: FEAT-005
title: Sector Rotation RRG, Performance & Momentum Tab
category: feature
priority: P2
status: Completed
components:
  - common-lib
  - quant-pwa
completed_release: v1.3.9
completed_at: 2026-12-31
problem_statement: Daily sector rotation checks require leaving Quant AI for external sites with no owned historical RRG data in Postgres.
expected_impact: High - daily pre-market and intraday sector leadership visibility backed by owned TimescaleDB history.
usage_frequency: daily
maintenance_cost: Low - 12 liquid ETFs via yfinance EOD + optional live IBKR spot reuse; <2MB/yr DB footprint, zero new containers.
purpose_verdict: SHIP
purpose_notes: "Zero overlap in system-map.yaml. Split into Slice 1 (FEAT-005: Schema, Pipeline, API) and Slice 2 (FEAT-006: Frontend Sectors Tab)."
created: 2026-12-29
---

# FEAT-005: Sector Rotation RRG, Performance & Momentum Tab

## Summary
_Describe scope and concrete outcome._
