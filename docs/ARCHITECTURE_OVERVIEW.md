# 🏛️ System Architecture Overview

## 1. System Vision & Core Value Proposition

The **Quant System** is an end-to-end quantitative options intelligence and automation ecosystem. It bridges institutional market microstructure (Dealer Gamma Exposure, Delta Exposure, Option Flow, Algorithmic Price Levels) with modern generative AI agents, low-latency mobile interfaces, and real-time Discord community alerting.

---

## 2. Component Taxonomy & Responsibilities

| Subsystem | Repository / Directory | Technology Stack | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **Shared Core Library** | `common-lib` | Python 3.13, SQLAlchemy, Pandas, Pydantic, Psycopg 3, Oracledb | Unified database connectors (PostgreSQL / TimescaleDB & Oracle legacy fallback), native `ON CONFLICT` upserts, connection pooling, push alerts (`ntfy`), and shared mathematical utilities. |
| **Configuration Hub** | `common_config` | YAML, Markdown, Git | Central metadata catalog (`db_catalog.yaml`), steering documents, and environment specs. |
| **Quant AI Modular Monolith** | `quant-pwa` | HTML5 Canvas, Vanilla JS, CSS3, FastAPI, Gemini SDK | High-performance modular monolith embedding in-process options calculation engine, defensive circuit breaker, dynamic split-model router, sub-300ms SSE streaming, and MCP server. |
| **Options Analytics API** | `gexdex-api` *(Legacy/Standalone)* | FastAPI, ThreadPoolExecutor, Pydantic, Requests | *Embedded in-process within `quant-pwa` Gateway for 0.6ms zero-network-hop execution; standalone container optional for external tooling.* |
| **Quant Levels ETL** | `quant-level-pipeline` | Python, BeautifulSoup4, Dateutil, PostgreSQL / TimescaleDB | Scrapes daily quantitative resistance, support, and bounce levels from TradingEdge, parsing structured price ladders into PostgreSQL. |
| **IBKR Tick Ingestion** | `ibkr-historical-data-pipeline` | Python, `ib_insync`, Pandas, PostgreSQL / TimescaleDB | Connects to Interactive Brokers Gateway to extract historical 1-min, 5-min, and 1-hour OHLCV and volume-weighted average price (WAP) bars. |
| **MM DEX/GEX Pipeline** | `mm-dex-gex-pipeline` | Python, Requests, Pandas, PostgreSQL / TimescaleDB | Batch pipeline extracting complete market-maker exposure tables across strike ladders and persistence into relational tables. |
| **Unusual Option Flow** | `unusual-option-flow-pipeline` | Python, Requests, Pandas, PostgreSQL / TimescaleDB | Scans institutional options flow, filtering for unusual Volume/Open Interest ratios and aggressive high-premium blocks (> $100k). |
| **Discord Quant Bot** | `discord-quant-bot` *(Archived)* | Python, `discord.py` | *Decommissioned in favor of mobile Quant PWA frontend.* |

---

## 3. Network Topology & Unified Architecture Map

<!-- BEGIN:AUTO_TOPOLOGY -->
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
<!-- END:AUTO_TOPOLOGY -->

---

## 4. Key Architectural Patterns

1. **Unified Modular Monolith with Defensive Circuit Breakers:**
   The `quant-pwa` Gateway embeds options analytics in-process (`GexDexService`), reducing tool execution latency from `~15ms` network loopback to **`0.6ms` RAM lookup**. A stateful `CircuitBreaker` (`CLOSED`/`OPEN`/`HALF_OPEN`) with a 25s deadline guarantees that scraper timeouts or 3rd-party outages instantly fall back to cached closing snapshots without crashing the Gateway or dropping user chat sessions.
2. **Dynamic Split-Model Router:**
   Requests are dynamically classified into execution tiers:
   * **Tier 1 (Fast Worker):** `gemini-3.5-flash-lite` (`budget=0`, sub-300ms TTFT) for single-ticker lookups and fast data extraction.
   * **Tier 2 (Strategic Synthesizer):** `gemini-3.7-flash` (`budget=512`, deep analytical reasoning) for multi-source macro cross-synthesis.
3. **PostgreSQL 16 + TimescaleDB Persistence Engine (DB-01):**
   The Quant System transitioned from Oracle XE (4GB–8GB RAM footprint, high disk I/O) to an ultra-lean PostgreSQL 16 + TimescaleDB container (`quant-db` on host port `5435`, internal port `5432`). This reduced database memory footprint from >6GB to **~250MB (95% memory drop)** while providing sub-2ms query latency via composite B-tree indexes and eliminating temporary UUID staging tables in favor of atomic `ON CONFLICT (pk...) DO UPDATE SET ...` upsert clauses.
4. **Idempotent Database Persistence & Connection Pooling:**
   All ETL pipelines and the `quant-pwa` Gateway leverage `common_lib.connectors.postgres` with pooled `psycopg 3` connections (`pool_size=5`, `max_overflow=10`, `pool_recycle=1800`, `pool_pre_ping=True`) ensuring fail-safe reconnects and zero connection leakage.
5. **Asymmetric SSE Payload Separation & Client-Side Canvas Charting:**
   Full 40KB strike distribution arrays are emitted directly to the client's GPU via native HTML5 `<canvas>` over SSE (`event: tool_ui`), while returning a compact ~150-token quantitative brief to Gemini, cutting token costs by 85–90% and eliminating LLM chart hallucination.
6. **Pluggable Model Context Protocol (MCP):**
   The Gateway exposes a standardized JSON-RPC/SSE MCP hub allowing AI agents to dynamically discover and execute quant tools (`get_gexdex`, `get_strike_distribution`, `get_market_status`, `get_unusual_flow`).
7. **Top 20 RAM Pre-Cache Warmer & Persistent HTTP/2 Pooling:**
   A background market-hours asyncio cron pre-warms the 20 most liquid benchmark tickers in RAM every 3 minutes, yielding `0.0ms` responses for >95% of user traffic while persistent HTTP/2 connection pooling reuses TCP sockets for cold scrapes.
8. **In-Memory Ring Buffer Remote Logging & Distributed Tracing:**
   Every request is correlated by a unique 6-character trace ID (`tr-xxxxxx`). The Gateway stores the last 200 logs in an in-memory ring buffer accessible via `GET /api/diagnostics/logs`, enabling real-time remote debugging directly from DSM containers without SSH access.
9. **Rule 5 Strict Completeness Invariant:**
   Guarantees that every ticker requested in a batch query is explicitly accounted for in the output breakdown table with zero dropped rows.
