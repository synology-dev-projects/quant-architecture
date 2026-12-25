# Parallel Worktrees & Rebase-and-Retest Merge Queue Guide

Run **2–4 independent fixes or features concurrently** without splitting `quant-pwa` into microservices. This follows the Google/Meta/Shopify **Isolated Worktrees + Per-Task Protocol State + Serialized Rebase-and-Retest Merge Queue** pattern.

---

## 1. When to Run in Parallel vs. Serial

- **Parallel (Safe):** Disjoint vertical slices (e.g., `routers/watchlists.py`, `routers/flow_aggregate.py`, `quant-level-pipeline`).
- **Serial (Sequence First):** Changes that touch shared core files (`common-lib`, `gateway/app/main.py`, shared CSS tokens, or the same DB table schema).

---

## 2. Step-by-Step Workflow

### Step 1: Create Isolated Worktrees
```powershell
python scripts/worktree_manager.py create --repo quant-pwa --prefix fix --task-id fix-a
python scripts/worktree_manager.py create --repo quant-pwa --prefix fix --task-id fix-b
```
Each worktree lives under `.worktrees/quant-pwa/<task-id>` while your main `quant-pwa/` checkout stays clean on `develop2`.

### Step 2: Run Protocol Graph Independently in Each Worktree
Pass `--task <task-id>` (or simply `cd` into the worktree, where `protocol_graph.py` auto-detects the task ID from the folder and branch name):
```powershell
python scripts/protocol_graph.py --task fix-a start --type bug --name "watchlist stale badge"
python scripts/protocol_graph.py --task fix-a plan-approve --tier S
python scripts/protocol_graph.py --task fix-a red --test gateway/tests/test_reproduce_fix_a.py
# ...apply surgical fix inside .worktrees/quant-pwa/fix-a...
python scripts/protocol_graph.py --task fix-a green
python scripts/protocol_graph.py --task fix-a audit
git -C .worktrees/quant-pwa/fix-a add -A
git -C .worktrees/quant-pwa/fix-a commit -m "fix(fix-a): resolve watchlist stale badge"
```

View all active parallel workflows at any time:
```powershell
python scripts/protocol_graph.py list
```

### Step 3: Land via the Merge Queue (Catches Conflicts & Semantic Clashes)
```powershell
# Land one fix
python scripts/merge_queue.py land --repo quant-pwa --task-id fix-a

# Or land a whole batch serially in one locked release train
python scripts/merge_queue.py land-batch --repo quant-pwa --task-ids fix-a,fix-b
```
For each task, `merge_queue.py`:
1. Acquires `.worktrees/.merge_queue.lock`.
2. Verifies protocol guards in `.protocol_states/<task-id>.json`.
3. Rebases the branch onto the latest `develop2` (aborts cleanly on textual conflict).
4. Re-runs the full offline Pre-Flight suite (`pytest -m "not integration"`, `audit_layout.js` when frontend changed, `bump_version.py --check`) **on the rebased tree**.
5. Lands the fix as **1 atomic squashed commit** on `develop2` and cleans up the worktree, branch, and task state.

### Step 4: One Staging Visual Pass (`:8096`) → Promote to Prod (`:8095`)
```powershell
python scripts/push_fleet.py --branch develop2
# Visually inspect the batch on http://192.168.1.68:8096
python scripts/protocol_graph.py staging-verify
python scripts/protocol_graph.py prod-authorize
python scripts/protocol_graph.py promote-prod
```

---

## 3. 5-Second Atomic Revert (If 1 Fix Fails on Staging)

If `fix-b` looks off on `:8096` while `fix-a` is healthy:
```powershell
python scripts/merge_queue.py revert --repo quant-pwa --sha <fix-b-commit-sha>
```
`fix-a` stays on `develop2` and ships immediately while you rework `fix-b`.

---

## 4. Queue Inspection

```powershell
python scripts/merge_queue.py status --repo quant-pwa
python scripts/worktree_manager.py list
```
