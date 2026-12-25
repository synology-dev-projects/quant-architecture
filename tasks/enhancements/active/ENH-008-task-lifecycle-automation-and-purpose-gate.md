---
id: ENH-008
title: Automated Multi-Task Lifecycle Tracking & Mandatory Feature Purpose Gate
category: enhancement
priority: P2
status: Staged
components:
  - quant-architecture
  - quant-pwa
  - harness-scripts
claimed_by: racha
claimed_branch: feat/ENH-008
claimed_at: "2026-12-25T08:06:03Z"
staged_sha: 51b4516
staged_at: "2026-12-25T08:07:12Z"
created: 2026-12-25
---

# ENH-008: Automated Multi-Task Lifecycle Tracking & Mandatory Feature Purpose Gate

## 1. Brain Dump / Goal
Rework how tasks/tickets are created, claimed, and completed across parallel agent sessions so that:
1. **Zero redundant work across parallel chats:** Task status (`Backlog` → `In Progress` → `Staged` → `Completed`) updates automatically when a task starts, lands in `merge_queue.py`, or promotes to `master`.
2. **No aimless vibecoding:** Every new feature must declare an explicit **Intention / Purpose** upfront (what concrete user/trading/ops problem it solves, how often it will be used, and what success looks like).
3. **Adversarial LLM Purpose Review ("Judge My Purpose"):** Before any planning or coding begins, the agent must critically challenge the feature's value, ROI, maintenance burden, and whether an existing capability already covers 80% of it—pushing back hard when an idea isn't practical.

## 2. Proposed Design Direction (When Picked Up)
1. **Machine-readable task registry (`tasks/tasks.yaml` or frontmatter scanner) + generated `BOARD.md`:**
   - Single CLI (`scripts/task_manager.py` or hooked into `protocol_graph.py`) to `create`, `claim`, `list`, `complete`, and regenerate `BOARD.md` automatically.
   - `protocol_graph.py --task <ID> start` automatically marks `<ID>` as `In Progress` (with active branch/worktree/timestamp) and **warns/blocks** if another chat already claimed it.
   - `merge_queue.py land` marks `<ID>` as `Staged`; `promote-prod` moves the ticket to `completed/` and marks it `Completed`.
2. **Mandatory Intention Schema on Every Feature Ticket:**
   - `problem_statement`: What concrete friction or blind spot exists today?
   - `expected_impact`: What decision or workflow gets measurably faster/better?
   - `usage_frequency`: Daily / weekly / one-off?
   - `maintenance_cost`: New pipelines, APIs, RAM, or UI surfaces added?
   - `kill_criteria`: What makes us skip or defer this?
3. **Built-in "Judge My Purpose" Intake Gate (`PHASE_0_INTAKE`):**
   - Add a mandatory rubric to `captain-orchestrator` / `feature` skill requiring the LLM to give an honest **Ship / Defer / Kill** verdict with blunt Staff-Engineer pushback before drafting `implementation_plan.md`.
