---
name: feature
description: >-
  MANDATORY: Activate this skill whenever the user types /feature, /new-feature,
  or requests new functionality, enhancement, or capability. Enforces the
  6-Phase Feature Lifecycle on the deterministic Protocol Graph State Engine.
---

# 🚀 Feature Development Protocol (`/new-feature`, `/feature`)

Whenever the user requests a new feature, architecture capability, or functional enhancement:

## Phase 0: Graph State Initialization & Scoping Triage
1. Initialize the feature on the deterministic state engine:
   ```bash
   python scripts/protocol_graph.py start --type feature --name "<feature-slug>"
   ```
2. Verify active node is `PHASE_0_INTAKE`:
   ```bash
   python scripts/protocol_graph.py status
   ```
3. Conduct targeted scoping: auto-infer requirements from ticket spec (`BOARD.md`) or interview user if ambiguous.
4. **Mandatory "Judge My Purpose" Gate (Anti-Vibecoding Check):**
   - **Never self-fill intention fields:** Ask the user to state their own intention first (what hurts today, expected impact, usage frequency) before judging or running `task_manager.py judge`.
   - Capture the 4 intention fields (`problem_statement`, `expected_impact`, `usage_frequency`, `maintenance_cost`) via `scripts/task_manager.py judge`.
   - Check `quant-architecture/system-map.yaml` for existing overlap.
   - Deliver a blunt Staff-Engineer verdict: **`SHIP`**, **`DEFER`**, or **`KILL`** (push back explicitly if the feature duplicates existing functionality, has low usage frequency, or adds unjustified maintenance/NAS RAM overhead).
   - `protocol_graph.py --task <ID> plan-approve` blocks unless `purpose_verdict == SHIP` (or user explicitly authorizes `--override-purpose`).
5. Calculate workload blast radius (Tier S, Tier M, Tier L).

## Phase 1: Implementation Plan & User Approval Gate (HARD GATE 1)
1. Draft or update `implementation_plan.md` bundling:
   - Architectural design & trade-offs.
   - Exact files to `[NEW]`, `[MODIFY]`, or `[DELETE]`.
   - Automated test verification commands.
   - Recommended Execution Tier (`Tier S`, `Tier M`, or `Tier L`).
2. Set `RequestFeedback: true` on artifact metadata.
3. **STOP AND WAIT** for user approval (`"approved"`).
4. Record approval in state engine:
   ```bash
   python scripts/protocol_graph.py plan-approve --tier <S|M|L>
   ```

## Phase 2 & 3: Scaled Execution Engine (Tiers S, M, L)
- **Tier S (Surgical / Solo Track)**: Lead Agent implements in-place. Passes unit/repro tests in $<5$s.
- **Tier M (Domain Crew Track)**: Parallel Backend + Frontend subagents. Chrome DevTools MCP visual audits (375/768/1280px).
- **Tier L (Full Fleet Track)**: Cross-repo isolated git worktrees (`scripts/worktree_manager.py`). Topologically sequenced builds.

## Phase 4: Adversarial Quality & Architecture Reviews
1. Review diff against invariants:
   - **Tier S/M**: `AdversarialQualityAuditor` diff audit.
   - **Tier L**: `AdversarialQualityAuditor` **and** `EnterpriseArchitectureReviewer` (1,000 DAU & NAS RAM).
2. Any 🔴 **CRITICAL** flag or dealbreaker immediately spawns `reviewer-dealbreaker`.
3. Run the audit check:
   ```bash
   python scripts/protocol_graph.py audit
   ```

## Phase 5: Staging Deployment Gate (Manual Visual Check - HARD GATE 2)
1. Commit changes on `develop2`: `feat(<scope>): <description>`.
2. Push to `origin develop2` (Staging container on port `:8096`).
3. Verify fleet CI:
   ```bash
   python scripts/protocol_graph.py staging-verify
   ```
4. **HALT FOR USER LIVE VISUAL CHECK**:
   - User inspects live site on `http://192.168.1.68:8096/`.
   - If user reports a defect, immediately spawn `python scripts/protocol_graph.py staging-bug --name "<issue>"`.

## Phase 6: Production Promotion Gate (Rule 3 Protection)
1. **HALT.** Never push directly to `master`.
2. Prompt for explicit approval (`"approved"`, `"push to prod"`).
3. Authorize production:
   ```bash
   python scripts/protocol_graph.py prod-authorize
   ```
4. Execute automated promotion:
   ```bash
   python scripts/protocol_graph.py promote-prod
   ```
5. Update living docs in `quant-architecture/docs/` and `BOARD.md`, then run:
   ```bash
   python scripts/protocol_graph.py reset
   ```
