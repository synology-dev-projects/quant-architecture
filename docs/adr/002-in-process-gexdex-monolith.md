# ADR-002: In-Process GEX/DEX Modular Monolith with Defensive Circuit Breaker

- **Status:** Accepted
- **Date:** 2026-09-01
- **Related Ticket:** `P0_UNIFIED_MODULAR_MONOLITH`

## Context
Running `gexdex-api` as a separate Docker container added ~15 ms loopback latency, extra container RAM overhead on the Synology NAS, and brittle cross-container failure modes during TradingEdge scraper timeouts.

## Decision
Embed `GexDexService` directly in-process inside the `quant-pwa` FastAPI Gateway, backed by a Top-20 RAM SWR pre-cache warmer (3-minute market-hours cycle) and a stateful `CircuitBreaker` (`CLOSED` / `OPEN` / `HALF_OPEN`, 25s deadline) that falls back to cached closing snapshots on upstream failure.

## Consequences
- **Positive:** Tool lookup latency dropped from ~15 ms to **0.6 ms** in-RAM; eliminated one container from the NAS RAM budget; chat streams stay alive during upstream outages.
- **Trade-off:** Gateway process owns both HTTP serving and options computation; CPU-heavy calculations must stay bounded/vectorized so the asyncio event loop is never blocked.
