---
id: ENH-012
title: Bloombergify Entire Quant PWA UI & Enforce Unified Design System
category: enhancement
priority: P1
status: Completed
components:
  - quant-pwa/frontend
  - .agents/rules
  - .agents/skills
completed_release: -
completed_at: 2026-12-31
purpose_verdict: SHIP
purpose_notes: Daily use, high scannability impact, net-negative maintenance cost via shared CSS token layer and CI drift guard, zero NAS RAM overhead.
created: 2026-12-30
---

# ENH-012: Bloombergify Entire Quant PWA UI & Enforce Unified Design System

## Summary
Daily active PWA usage suffers from 4 incompatible visual themes across tabs (Bloomberg Terminal, GitHub Dark, Cyberpunk Glassmorphism, Generic SaaS), hurting scannability and causing new UI work to drift.
