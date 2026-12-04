# ADR-003: Dynamic Split-Model Router & Asymmetric SSE Payload Separation

- **Status:** Accepted
- **Date:** 2026-09-05

## Context
Sending 40 KB strike-distribution arrays through a single heavy reasoning model inflated LLM token costs, increased mobile Time-To-First-Token (TTFT) above 3 seconds, and risked numeric hallucination in chart tables.

## Decision
1. **Split-Model Router:** Route single-ticker lookups to **Tier 1** (`gemini-3.5-flash-lite`, `budget=0`, omitting `thinking_config`) for sub-300ms TTFT, and multi-source macro synthesis to **Tier 2** (`gemini-3.7-flash`, `budget=512`).
2. **Asymmetric SSE Separation:** Emit full 40 KB strike arrays directly to the client HTML5 Canvas via `event: tool_ui`, while feeding only a compact ~150-token quantitative summary to Gemini.

## Consequences
- **Positive:** Slashes LLM token usage by ~85–90%, eliminates chart-number hallucination, and delivers sub-300ms streaming TTFT on mobile.
- **Trade-off:** Frontend and Gateway must maintain a strict contract on `event: tool_ui` and `event: metrics` SSE frames (enforced by trace ID `tr-xxxxxx` telemetry).
