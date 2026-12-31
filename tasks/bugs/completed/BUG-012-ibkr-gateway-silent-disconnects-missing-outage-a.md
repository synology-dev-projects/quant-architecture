---
id: BUG-012
title: IBKR Gateway Silent Disconnects & Missing Outage Alerting
category: bug
priority: P2
status: Completed
components:
  - common-lib
  - quant-pwa
  - nas-infra
completed_release: v1.4.0
completed_at: 2026-12-31
created: 2026-12-25
---

# BUG-012: IBKR Gateway Silent Disconnects & Missing Outage Alerting

## Summary
IBKR Gateway (:4001) keeps closing/disconnecting silently and no alert is sent when it goes down, causing stale data or silent fallbacks.

## Ideas / Starting Points (When Picked Up)
1. **Root cause investigation on Synology NAS (`ssh synology`):** Inspect IBKR Gateway container logs, OOM kills (`docker inspect` OOMKilled / memory limit), IBC auto-restart / 2FA re-auth schedule, and daily IBKR reset window.
2. **Active health watchdog + `ntfy` alerting:** Leverage existing `scripts/check_ibkr_stack.py` and `common_lib` `ntfy` push alerts (with cooldown/dedup so it doesn't spam) to alert immediately on TCP `:4001` or API handshake failure—and optionally send a recovery notice when back online.
3. **Gateway surface:** Expose IBKR Gateway live health status in `/api/health` (and/or Cockpit stale banner) so outages are never silent.
