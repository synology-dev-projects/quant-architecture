<!-- AUTO-GENERATED FILE — DO NOT EDIT MANUALLY -->
<!-- Source of Truth: quant-architecture/system-map.yaml -->
<!-- Regenerate with: python scripts/system_map.py generate -->

# Quant System Feature Map

## 1. System Topology (Auto-Generated)

```mermaid
graph LR
    subgraph External["External Sources"]
        EXT_tradingedge["tradingedge (scraper)"]
        EXT_ibkr_gateway["ibkr_gateway (socket)"]
        EXT_gemini_api["gemini_api (llm)"]
        EXT_sec_edgar["sec_edgar (http_api)"]
        EXT_ntfy["ntfy (push_alert)"]
    end
    subgraph Pipelines["Tier 2: Data Pipelines"]
        REPO_quant_level_pipeline["quant-level-pipeline"]
        REPO_unusual_option_flow_pipeline["unusual-option-flow-pipeline"]
        REPO_ibkr_historical_data_pipeline["ibkr-historical-data-pipeline"]
        REPO_market_confluence_pipeline["market-confluence-pipeline"]
        REPO_gexdex_snapshot_pipeline["gexdex-snapshot-pipeline"]
        REPO_economic_events_pipeline["economic-events-pipeline"]
        REPO_sec_filings_pipeline["sec-filings-pipeline"]
    end
    subgraph Core["Tier 1 & Tier 3: Core & App"]
        REPO_common_lib["common-lib"]
        REPO_quant_pwa["quant-pwa :8095, :8096, :8000"]
    end
    subgraph DataTier["Data Stores"]
        DS_timescaledb[("PostgreSQL 16 + TimescaleDB :5435")]
    end
    EXT_gemini_api --> REPO_economic_events_pipeline
    EXT_gemini_api --> REPO_gexdex_snapshot_pipeline
    EXT_gemini_api --> REPO_quant_pwa
    EXT_gemini_api --> REPO_unusual_option_flow_pipeline
    EXT_ibkr_gateway --> REPO_gexdex_snapshot_pipeline
    EXT_ibkr_gateway --> REPO_ibkr_historical_data_pipeline
    EXT_ibkr_gateway --> REPO_quant_pwa
    EXT_ntfy --> REPO_quant_level_pipeline
    EXT_sec_edgar --> REPO_sec_filings_pipeline
    EXT_tradingedge --> REPO_gexdex_snapshot_pipeline
    EXT_tradingedge --> REPO_market_confluence_pipeline
    EXT_tradingedge --> REPO_quant_level_pipeline
    EXT_tradingedge --> REPO_unusual_option_flow_pipeline
    REPO_economic_events_pipeline --> DS_timescaledb
    REPO_gexdex_snapshot_pipeline --> DS_timescaledb
    REPO_ibkr_historical_data_pipeline --> DS_timescaledb
    REPO_market_confluence_pipeline --> DS_timescaledb
    REPO_quant_level_pipeline --> DS_timescaledb
    REPO_quant_pwa <--> DS_timescaledb
    REPO_unusual_option_flow_pipeline --> DS_timescaledb
```

## 2. Vertical Feature Capability Matrix

| Feature | Status | Repos | APIs / MCP | Tables | External Sources | ADR |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| **Cockpit GEX/DEX Analytics & AI Synthesis** (`cockpit_gexdex`) | `prod` | `quant-pwa`, `gexdex-snapshot-pipeline`, `common-lib` | 10 REST / 2 MCP | `gexdex_snapshots`, `ibkr_option_chain_cache`, `chat_history` | tradingedge, ibkr_gateway, gemini_api | [ADR](adr/002-in-process-gexdex-monolith.md) |
| **Unusual Options Flow & Thematic Clusters** (`unusual_options_flow`) | `prod` | `unusual-option-flow-pipeline`, `quant-pwa`, `common-lib` | 8 REST / 1 MCP | `unusual_whales_flow_te`, `unusual_oi_changes_te`, `ticker_semantic_profiles` | tradingedge, gemini_api | [ADR](adr/003-split-model-router.md) |
| **Quant Levels Terminal & SPX Alert Monitor** (`quant_levels_terminal`) | `prod` | `quant-level-pipeline`, `quant-pwa`, `common-lib` | 9 REST | `quant_lvl_data_te`, `ibkr_historical_te` | tradingedge, ntfy | [ADR](adr/001-timescaledb-migration.md) |
| **Market Overview & IBKR Historical Candlesticks** (`market_overview_candles`) | `prod` | `ibkr-historical-data-pipeline`, `quant-pwa`, `common-lib` | 1 REST | `ibkr_historical_te`, `ticker_data_ibkr` | ibkr_gateway | [ADR](adr/001-timescaledb-migration.md) |
| **Market Confluence Scanner & Radar Table** (`confluence_radar_scanner`) | `prod` | `market-confluence-pipeline`, `quant-pwa`, `common-lib` | 5 REST | `market_confluence_scores`, `quant_lvl_data_te`, `unusual_whales_flow_te`, `unusual_oi_changes_te` | tradingedge | - |
| **Watchlists & Live Quote Polling** (`watchlists_live_quotes`) | `prod` | `quant-pwa`, `common-lib` | 7 REST | `watchlists` | ibkr_gateway | - |
| **Macroeconomic Events Calendar & RAG Context** (`economic_events_macro`) | `prod` | `economic-events-pipeline`, `quant-pwa`, `common-lib` | 4 REST | `economic_events` | gemini_api | - |
| **Pipeline Orchestration & DAG Status Console** (`pipeline_orchestration_dag`) | `prod` | `quant-pwa`, `common-lib` | 3 REST | `pipeline_runs` | - | - |
| **Polymorphic MCP Server Hub** (`mcp_agent_hub`) | `prod` | `quant-pwa` | 4 REST / 1 MCP | - | gemini_api | - |
| **SEC 10-K/10-Q Material Risk Factor Ingestion** (`sec_filings_ingestion`) | `planned` | `sec-filings-pipeline`, `common-lib` | 0 REST | - | sec_edgar | - |

## 3. Feature Vertical Slices

### Cockpit GEX/DEX Analytics & AI Synthesis (`cockpit_gexdex`)
- **Status:** `prod`
- **Intent:** Sub-second mobile dealer GEX/DEX strike ladder, pure-IBKR momentum KPIs, and objective AI microstructure synthesis.
- **UI Entry:** quant-pwa/frontend (Cockpit tab, HTML5 Canvas strike ladder & SSE synthesis)
- **Repos:** `quant-pwa`, `gexdex-snapshot-pipeline`, `common-lib`
- **Entry Files:** `quant-pwa/gateway/app/engine/gexdex/facade.py`, `quant-pwa/gateway/app/engine/gexdex/ibkr_provider.py`, `quant-pwa/gateway/app/engine/gexdex/chain_cache.py`, `quant-pwa/gateway/app/routers/cockpit.py`, `quant-pwa/gateway/app/core/momentum_kpis.py`, `common-lib/common_lib/extractors/ibkr_gexdex.py`
- **REST Routes:** `GET /api/cockpit/data`, `POST /api/cockpit/data`, `GET /api/cockpit/synthesis/stream`, `POST /api/cockpit/synthesis/stream`, `GET /api/v1/gexdex`, `GET /api/v1/gexdex/assistant-summary`, `GET /api/v1/gexdex/chart.png`, `GET /api/v1/gexdex/strikes`, `GET /api/snapshot/status`, `POST /api/snapshot/sync`
- **MCP Tools:** `get_gexdex`, `get_strike_distribution`
- **Tables:** `gexdex_snapshots`, `ibkr_option_chain_cache`, `chat_history`
- **External Sources:** `tradingedge`, `ibkr_gateway`, `gemini_api`
- **Invariants:**
  - IBKR Gateway (:4001) is primary; CBOE HTTP 403 fast-skips for 15m.
  - GEX uses 1%-move scaling (x 0.01) across both Live IBKR and After-Hours Dynamic BSM.
  - call_put_ratio = total_call_dex / total_put_dex (Dollar Delta ratio).
  - RTH serves ibkr_option_chain_cache via SWR (<150ms) with 1h freshness cap, stale badge, and DB-seeded conIds.
  - Momentum KPIs strip uses pure-IBKR metrics (momentum_kpis.py).
  - GET /api/health returns exact deployed version, build (YYYY-MM-DD-<sha>), and environment.
- **Tests:** `quant-pwa/gateway/tests/test_momentum_kpis.py`, `quant-pwa/gateway/tests/test_cockpit_router.py`, `quant-pwa/gateway/tests/test_refactor_characterization.py`, `quant-pwa/gateway/tests/test_reproduce_docker_version_path.py`, `quant-pwa/gateway/tests/test_security_config.py`
- **Decision Record:** [docs/adr/002-in-process-gexdex-monolith.md](adr/002-in-process-gexdex-monolith.md)

### Unusual Options Flow & Thematic Clusters (`unusual_options_flow`)
- **Status:** `prod`
- **Intent:** Surface institutional unusual options flow, daily OI increases/decreases, and thematic clusters with objective AI summaries.
- **UI Entry:** quant-pwa/frontend (Flow tab, aggregate tables, thematic clusters & AI synthesis)
- **Repos:** `unusual-option-flow-pipeline`, `quant-pwa`, `common-lib`
- **REST Routes:** `GET /api/flow/aggregate`, `GET /api/flow/daily-tape`, `GET /api/flow/dates`, `GET /api/flow/status`, `GET /api/flow/synthesis/stream`, `POST /api/flow/synthesis/stream`, `GET /api/flow/thematic-clusters`, `POST /api/flow/sync`
- **MCP Tools:** `get_unusual_flow`
- **Tables:** `unusual_whales_flow_te`, `unusual_oi_changes_te`, `ticker_semantic_profiles`
- **External Sources:** `tradingedge`, `gemini_api`
- **Invariants:**
  - Flow incremental sync uses item_date > cutoff_date with zero day offsets.
  - Daily tape exposes both Large OI Increase and Decrease rows from unusual_oi_changes_te.
- **Tests:** `quant-pwa/gateway/tests/test_flow_aggregate.py`, `quant-pwa/gateway/tests/test_flow_dates.py`, `quant-pwa/frontend/tests/test_flow_daily_tape.js`
- **Decision Record:** [docs/adr/003-split-model-router.md](adr/003-split-model-router.md)

### Quant Levels Terminal & SPX Alert Monitor (`quant_levels_terminal`)
- **Status:** `prod`
- **Intent:** Display daily TradingEdge SPX quant support/resistance levels, 4-pillar move conviction, macro context, and proximity alerts.
- **UI Entry:** quant-pwa/frontend (Quant Levels tab, price ladders & alert status)
- **Repos:** `quant-level-pipeline`, `quant-pwa`, `common-lib`
- **Entry Files:** `quant-pwa/gateway/app/quant_levels/router.py`, `quant-pwa/gateway/app/quant_levels/move_conviction.py`, `quant-pwa/gateway/app/quant_levels/macro_correlation.py`, `quant-pwa/gateway/app/quant_levels/schedule.py`, `quant-pwa/gateway/app/quant_levels/candles_repository.py`
- **REST Routes:** `GET /api/quant-levels/alerts/recent`, `GET /api/quant-levels/alerts/status`, `POST /api/quant-levels/alerts/test`, `GET /api/quant-levels/candles`, `GET /api/quant-levels/data`, `GET /api/quant-levels/dates`, `POST /api/quant-levels/extract-date`, `GET /api/quant-levels/status`, `POST /api/quant-levels/sync`
- **Tables:** `quant_lvl_data_te`, `ibkr_historical_te`
- **External Sources:** `tradingedge`, `ntfy`
- **Invariants:**
  - Expected levels date rolls at 6:30 AM ET weekdays; weekends map to Friday.
  - Non-trading days with zero new items exit cleanly with code 0.
- **Tests:** `quant-pwa/gateway/tests/test_quant_levels_data_router.py`, `quant-pwa/gateway/tests/test_quant_levels_conviction_cards.py`, `quant-pwa/gateway/tests/test_quant_levels_macro_correlation.py`, `quant-pwa/gateway/tests/test_level_alert_monitor.py`
- **Decision Record:** [docs/adr/001-timescaledb-migration.md](adr/001-timescaledb-migration.md)

### Market Overview & IBKR Historical Candlesticks (`market_overview_candles`)
- **Status:** `prod`
- **Intent:** Serve historical OHLCV and VWAP candlestick bars for market overview charting.
- **UI Entry:** quant-pwa/frontend (Market Overview candlestick & VWAP view)
- **Repos:** `ibkr-historical-data-pipeline`, `quant-pwa`, `common-lib`
- **REST Routes:** `GET /api/market/candles`
- **Tables:** `ibkr_historical_te`, `ticker_data_ibkr`
- **External Sources:** `ibkr_gateway`
- **Invariants:**
  - Candlestick queries always read from TimescaleDB without blocking live IBKR sockets.
- **Tests:** `quant-pwa/gateway/tests/test_market_overview.py`, `quant-pwa/frontend/tests/test_overview_view.js`
- **Decision Record:** [docs/adr/001-timescaledb-migration.md](adr/001-timescaledb-migration.md)

### Market Confluence Scanner & Radar Table (`confluence_radar_scanner`)
- **Status:** `prod`
- **Intent:** Combine quant levels, unusual flow, and exposure signals into a unified sortable confluence radar and scanner.
- **UI Entry:** quant-pwa/frontend (Radar & Scanner tabs)
- **Repos:** `market-confluence-pipeline`, `quant-pwa`, `common-lib`
- **REST Routes:** `GET /api/radar/dates`, `GET /api/radar/unified-table`, `GET /api/scanner/by-date`, `GET /api/scanner/dates`, `GET /api/scanner/latest`
- **Tables:** `market_confluence_scores`, `quant_lvl_data_te`, `unusual_whales_flow_te`, `unusual_oi_changes_te`
- **External Sources:** `tradingedge`
- **Invariants:**
  - Unified radar table gracefully handles missing session flow by falling back to latest available date.
- **Tests:** `quant-pwa/gateway/tests/test_radar_router.py`, `quant-pwa/gateway/tests/test_scanner_router.py`, `quant-pwa/frontend/tests/test_radar_unified_table.js`

### Watchlists & Live Quote Polling (`watchlists_live_quotes`)
- **Status:** `prod`
- **Intent:** Manage custom ticker watchlists with low-latency batched live quotes.
- **UI Entry:** quant-pwa/frontend (Watchlists tab & live quote ticker strip)
- **Repos:** `quant-pwa`, `common-lib`
- **REST Routes:** `GET /api/watchlists`, `POST /api/watchlists`, `DELETE /api/watchlists/{watchlist_id}`, `GET /api/watchlists/available-tickers`, `GET /api/watchlists/{watchlist_id}/quotes`, `POST /api/watchlists/{watchlist_id}/tickers`, `DELETE /api/watchlists/{watchlist_id}/tickers/{ticker}`
- **Tables:** `watchlists`
- **External Sources:** `ibkr_gateway`
- **Invariants:**
  - Watchlist mutations require valid authenticated session tokens.
- **Tests:** `quant-pwa/gateway/tests/test_watchlists_router.py`, `quant-pwa/gateway/tests/test_quote_feed.py`, `quant-pwa/frontend/tests/test_watchlist_view.js`

### Macroeconomic Events Calendar & RAG Context (`economic_events_macro`)
- **Status:** `prod`
- **Intent:** Provide upcoming macroeconomic event schedules and RAG context for AI market synthesis.
- **UI Entry:** quant-pwa/frontend (Macro / Economic Events panel)
- **Repos:** `economic-events-pipeline`, `quant-pwa`, `common-lib`
- **REST Routes:** `GET /api/economic-events`, `GET /api/economic-events/macro`, `GET /api/economic-events/rag-context`, `POST /api/economic-events/sync`
- **Tables:** `economic_events`
- **External Sources:** `gemini_api`
- **Invariants:**
  - Economic events endpoints serve cached DB rows with zero blocking external LLM calls on read.
- **Tests:** `quant-pwa/gateway/tests/test_economic_events_api.py`, `quant-pwa/gateway/tests/test_macro_api.py`, `quant-pwa/frontend/tests/test_macro_view.js`

### Pipeline Orchestration & DAG Status Console (`pipeline_orchestration_dag`)
- **Status:** `prod`
- **Intent:** Monitor and manually trigger fleet ETL pipeline runs with live DAG health visibility.
- **UI Entry:** quant-pwa/frontend (Pipeline Telemetry & DAG modal)
- **Repos:** `quant-pwa`, `common-lib`
- **REST Routes:** `GET /api/pipelines/dag`, `GET /api/pipelines/status`, `POST /api/pipelines/run`
- **Tables:** `pipeline_runs`
- **Invariants:**
  - Manual pipeline trigger routes require authenticated session tokens.
- **Tests:** `quant-pwa/gateway/tests/test_pipelines_router.py`, `quant-pwa/gateway/tests/test_prefect_orchestration.py`

### Polymorphic MCP Server Hub (`mcp_agent_hub`)
- **Status:** `prod`
- **Intent:** Expose quantitative market tools over dual-transport SSE and JSON-RPC POST MCP endpoints for AI agents.
- **UI Entry:** External MCP Clients (SSE & JSON-RPC POST transport)
- **Repos:** `quant-pwa`
- **REST Routes:** `GET /sse`, `POST /sse`, `GET /messages`, `POST /messages`
- **MCP Tools:** `get_market_status`
- **External Sources:** `gemini_api`
- **Invariants:**
  - MCP responses enforce Zero Trade Advice and ADHD-friendly brevity.
- **Tests:** `quant-pwa/gateway/tests/test_mcp.py`, `quant-pwa/gateway/tests/test_tools.py`

### SEC 10-K/10-Q Material Risk Factor Ingestion (`sec_filings_ingestion`)
- **Status:** `planned`
- **UI Entry:** Planned (FEAT-003)
- **Repos:** `sec-filings-pipeline`, `common-lib`
- **External Sources:** `sec_edgar`

## 4. Repository Registry (Executable SSOT)

| Repository | Tier | Kind | CI | Deploy | Description |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `quant-architecture` | 0 | `meta` | No | No | Central living architecture registry, ADRs, generated Feature Map, and master task board. |
| `common-lib` | 1 | `library` | Yes | Yes | Shared PostgreSQL/TimescaleDB connectors, canonical SQL schemas, ntfy alerts, and math utilities. |
| `quant-level-pipeline` | 2 | `pipeline` | Yes | Yes | Scrapes TradingEdge daily quant support/resistance levels into PostgreSQL. |
| `unusual-option-flow-pipeline` | 2 | `pipeline` | Yes | Yes | Ingests institutional unusual options flow prints and premium blocks. |
| `ibkr-historical-data-pipeline` | 2 | `pipeline` | Yes | Yes | Extracts historical OHLCV and VWAP bars from Interactive Brokers Gateway. |
| `market-confluence-pipeline` | 2 | `pipeline` | Yes | Yes | Computes cross-signal market confluence scores across flow, levels, and exposure. |
| `gexdex-snapshot-pipeline` | 2 | `pipeline` | Yes | Yes | Captures closing and intraday dealer GEX/DEX strike ladder snapshots. |
| `economic-events-pipeline` | 2 | `pipeline` | Yes | Yes | Ingests macroeconomic calendar events and RAG context feeds. |
| `sec-filings-pipeline` | 2 | `pipeline` | No | No | Ingests SEC 10-K/10-Q filings and material risk factor disclosures (planned/staging). |
| `quant-pwa` | 3 | `app` | Yes | Yes | Mobile-first Quant AI PWA frontend + FastAPI modular monolith gateway, GEX/DEX engine, and MCP server. |
