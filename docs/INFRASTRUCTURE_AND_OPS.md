# Infrastructure, Synology NAS & CI/CD Operations

> **Canonical Repo & Tier Registry:** [system-map.yaml](../system-map.yaml) (read directly by `scripts/push_fleet.py` and `scripts/verify_fleet.py`)  
> **Target Host:** Synology NAS (`192.168.1.68`, DSM 7.2 Container Manager)

---

## 1. Host Topology & Port Allocation

- **Target Root:** `/volume2/homes/rachardv/git-repos/`
- **Docker Bridge Network:** `quant-system-network` (external)
- **Edge Routing:** Cloudflare Zero-Port Outbound Tunnel (`cloudflared`, production profile only)

| Environment | Branch | NAS Target Path | Ports | Exposure |
| :--- | :--- | :--- | :--- | :--- |
| **Staging** | `develop2` | `/volume2/homes/rachardv/git-repos/develop/<repo>` | Gateway `8001` / Frontend `8096` | LAN Only |
| **Production** | `master` | `/volume2/homes/rachardv/git-repos/master/<repo>` | Gateway `8000` / Frontend `8095` | Cloudflare 24/7 |
| **Database** | Shared | `quant-db` (PostgreSQL 16 + TimescaleDB) | Host `5435` -> Container `5432` | Internal (~250MB RAM) |

---

## 2. CI/CD Deployment Lifecycle

1. **Pre-Flight Gate (<10s):** AST compile checks, version parity (`bump_version.py --check`), Node.js DOM & layout geometry tests (`audit_layout.js`), and offline unit tests (`pytest -m "not integration"`).
2. **Staging Deploy (`develop2`):** Synology self-hosted runner syncs `/git-repos/develop/<repo>`, hydrates `.env` secrets, builds containers, and verifies `/api/health`.
3. **Human Visual Gate & Production Promotion:** Explicit authorization via `python scripts/protocol_graph.py prod-authorize` followed by `promote-prod`, which enforces the **System Map Drift Gate** (`python scripts/system_map.py check`) before merging to `master` and invoking `scripts/push_fleet.py`.
4. **Ephemeral Staging Teardown:** Production deploys automatically tear down `develop` staging containers (`docker compose down --remove-orphans`) to keep total NAS RAM within budget.

---

## 3. Automated Fleet Commands

```bash
# Validate living architecture map & regenerate docs
python scripts/system_map.py generate
python scripts/system_map.py check

# Install standardized pre-commit & Rule 3 pre-push hooks across all git repos
python scripts/install_all_hooks.py

# Push repos in topological order (Tier 1 -> Tier 2 -> Tier 3)
python scripts/push_fleet.py --branch develop2

# Verify GitHub Actions CI status across all CI-enabled repos
python scripts/verify_fleet.py --branch develop2
```
