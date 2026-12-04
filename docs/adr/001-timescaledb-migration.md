# ADR-001: PostgreSQL 16 + TimescaleDB Migration (Replacing Oracle XE)

- **Status:** Accepted
- **Date:** 2026-08-20
- **Related Ticket:** `FEAT-DB-01`

## Context
Oracle Database XE consumed 4–8 GB of RAM on the Synology NAS, created heavy disk I/O, and required temporary UUID staging tables (`TMP_*`) with dynamic `MERGE` statements to avoid concurrent cron race conditions.

## Decision
Migrate all production persistence to a single lean **PostgreSQL 16 + TimescaleDB** container (`quant-db` on host port `5435`) accessed via `common-lib` pooled `psycopg 3` connections (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`) using native atomic `INSERT ... ON CONFLICT DO UPDATE` upserts.

## Consequences
- **Positive:** Database memory dropped ~95% (from >6 GB to ~250 MB); sub-2ms indexed queries; eliminated DDL lock contention from temp staging tables.
- **Trade-off:** Legacy Oracle connector code remains deprecated fallback only; all new schemas must be registered in `common-lib/common_lib/schemas.py` and `quant-architecture/system-map.yaml`.
