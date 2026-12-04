# Quant System: Technical Design & Living Architecture Documentation

Welcome to the central technical design documentation for the **Quant System**—an institutional-grade quantitative options intelligence platform featuring dealer GEX/DEX analytics, historical IBKR bar pipelines, algorithmic quant levels, unusual options flow, macro RAG context, and a mobile-first Quant AI PWA with Gemini & MCP integration.

---

## Documentation Directory

| Document | Purpose & Scope |
| :--- | :--- |
| **[System Map Registry (SSOT)](../system-map.yaml)** | Machine-readable canonical source of truth for all repos, deploy tiers, features, REST routes, MCP tools, and TimescaleDB tables. |
| **[Feature Map (Auto-Generated)](FEATURE_MAP.md)** | Vertical capability matrix and per-feature slice mapping (`UI -> API/MCP -> Pipeline -> Table -> External Source`). |
| **[System Architecture Overview](ARCHITECTURE_OVERVIEW.md)** | High-level architectural patterns, modular monolith design, and auto-generated topology. |
| **[Infrastructure & Operations](INFRASTRUCTURE_AND_OPS.md)** | Synology NAS deployment topology, Cloudflare edge routing, CI/CD gates, and fleet commands. |
| **[Architecture Decision Records](adr/)** | Immutable 1-page records capturing the *why* behind major architectural choices. |
| **[Database & Data Models](DATABASE_AND_DATA_MODELS.md)** | *(Scheduled for Gate B retirement)* TimescaleDB schema and pooling details. |
| **[APIs & Gateways](APIS_AND_GATEWAYS.md)** | *(Scheduled for Gate B retirement)* Detailed gateway and SSE lifecycle notes. |
| **[ETL Pipelines & Ingestion](ETL_PIPELINES_AND_INGESTION.md)** | *(Scheduled for Gate B retirement)* Legacy pipeline deep dives. |
| **[Frontend Applications](FRONTEND_AND_BOT_APPLICATIONS.md)** | *(Scheduled for Gate B retirement)* Legacy frontend notes. |

---

## High-Level System Topology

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
