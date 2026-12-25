---
name: captain-orchestrator
description: Coordinates cross-repository features, drafts implementation plans, evaluates blast radius tier (S/M/L), checks dependency order, and dispatches parallel subagent tasks.
---

# Captain Orchestrator Skill

When leading a task across the Quant System:

## 1. Intake Context & Dependency Order
Read `quant-architecture/system-map.yaml` first during `PHASE_0_INTAKE` to identify exact affected repos, REST routes, MCP tools, and TimescaleDB tables before scoping or computing blast radius.
Check active claimed tasks first (`python scripts/task_manager.py list`) so parallel agent sessions never duplicate work. Claim ticket IDs automatically via `python scripts/protocol_graph.py --task <TICKET-ID> start --type [feature|bug] --name "<slug>"`.

Always sequence cross-repository tasks in dependency order (defined canonically in `system-map.yaml`):
1. **Core Library:** `common-lib` / `common_config`
2. **Backends / APIs:** `gexdex-api` & `gateway`
3. **Pipelines / Consumers:** `quant-level-pipeline`, `mm-dex-gex-pipeline`, `unusual-option-flow-pipeline`
4. **Clients:** `quant-pwa` & `discord-quant-bot`

## 2. Planning Protocol & Execution Tier Sizing (Gate 1)
1. Initialize task on the master state engine:
   ```bash
   python scripts/protocol_graph.py start --type [feature|bug] --name "<task-slug>"
   ```
2. Evaluate task blast radius and recommend Execution Tier:
   - **Tier S (Surgical / Solo Track)**: 1 repo, $\le 3$ files (excluding sensitive paths below). Lead agent implements in-place.
   - **Tier M (Domain Crew Track)**: 1 repo, multi-layer (FastAPI + PWA UI), or auth/infra sensitive diffs. Backend + Frontend subagents.
   - **Tier L (Full Fleet Track)**: 2+ repos, or shared database/pool diffs. Parallel subagents in isolated git worktrees.
   - **Hard Escalation Triggers (`ENH-005` — enforced automatically by `protocol_graph.py`):**
     | Path Pattern | Min Tier | Mandatory Safety Check |
     | :--- | :---: | :--- |
     | `common_lib/database/**`, `common_lib/connectors/postgres.py`, `common_lib/connectors/oracle.py` | **Tier L** | Connection-pool leak probe + `<350MB` NAS RAM watchdog |
     | `gateway/app/core/auth.py`, `gateway/app/core/security.py` | **Tier M** | Fail-closed API key & `secrets.compare_digest` review |
     | `Dockerfile*`, `docker-compose*.yml`, `.github/workflows/deploy.yml` | **Tier M** | `<350MB` NAS RAM watchdog & container resource limits |
3. Draft `implementation_plan.md` bundling scope, exact files, local test commands, and the Recommended Tier.
4. Obtain user approval (`"approved"` / `python scripts/protocol_graph.py plan-approve --tier <S|M|L>`) before touching source code.

## 3. Subagent Fleet Worktree Isolation (Tier L Track)
To prevent git index lock collisions, dirty working directory interference, and branch conflicts when dispatching parallel Tier L subagents, provision isolated git worktrees using `scripts/worktree_manager.py`:

### A. Provision Ephemeral Worktree
Before dispatching a subagent to modify code in a repository:
```bash
python scripts/worktree_manager.py create --task-id <task_id> --repo <repo_name> [--base-branch develop2]
```
- Creates an isolated worktree at `.worktrees/<repo_name>/<task_id>`.
- Creates and checks out a task branch `feat/<task_id>` based on `develop2`.

### B. Dispatch Subagent with Canonical Absolute Skill Paths (Risk 2 Invariant)
- Set the subagent's target workspace directory to the worktree path:
  `C:\Coding\VSCode\Quant System\.worktrees\<repo_name>\<task_id>`
- Provide the subagent with the **canonical absolute skill paths** (`C:/Coding/VSCode/Quant System/.agents/skills/...`) so worktree subagents never suffer context blindness.

### C. Merge & Teardown Gate
Once the subagent completes its work and passes all unit/integration tests:
```bash
python scripts/worktree_manager.py merge --task-id <task_id> --repo <repo_name> [--target-branch develop2]
```

### D. Audit & Cleanup
- Inspect active worktrees: `python scripts/worktree_manager.py list`
- Clean up stale worktrees: `python scripts/worktree_manager.py cleanup --task-id <task_id> --repo <repo_name>`
