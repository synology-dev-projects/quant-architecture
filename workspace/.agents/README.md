# 🚀 Enterprise Multi-Agent Development Architecture

> **System Standard:** L8 Autonomous Multi-Agent Engineering Fleet  
> **Location:** `.agents/`  
> **Master State Engine:** `scripts/protocol_graph.py`

---

## 🏛️ 1. Multi-Agent Fleet Hierarchy & Protocol Graph Integration

Our software engineering system operates on the deterministic **Protocol Graph State Engine** (`scripts/protocol_graph.py`) as the single master lifecycle, embedding the Multi-Agent Fleet inside Phase 2/3 (Build) and Phase 4 (Audit) scaled across **Tier S, Tier M, and Tier L**:

```mermaid
graph TD
    User["👨‍💻 Human Engineering Director (You)"] <--> Captain["🧭 Captain Orchestrator<br/>(scripts/protocol_graph.py Engine)"]

    subgraph Phase01 ["PHASE 0 & 1: Intake & Plan Approval"]
        Captain --> Plan["📋 implementation_plan.md<br/>(Bundles Scope, File Diffs & Execution Tier S/M/L)"]
        Plan <-->|"🛑 HUMAN GATE 1: plan-approve --tier <S|M|L>"| User
    end

    subgraph Phase23 ["PHASE 2 & 3: Scaled Execution Engine"]
        Captain -->|"Tier S (Surgical)"| Solo["⚡ Solo Lead Agent (In-Place Fix)"]
        Captain -->|"Tier M (Domain Crew)"| Crew["🛠️ Parallel Subagents (Backend + Frontend)"]
        Captain -->|"Tier L (Full Fleet)"| Fleet["🏛️ Cross-Repo Git Worktrees (worktree_manager.py)"]
    end

    subgraph Phase4 ["PHASE 4: Adversarial Audit"]
        Solo & Crew & Fleet --> QReview["🔍 AdversarialQualityAuditor (Security, Math, Concurrency)"]
        Fleet --> AReview["🏛️ EnterpriseArchitectureReviewer (1,000 DAU & NAS RAM)"]
    end

    subgraph Phase56 ["PHASE 5 & 6: Staging & Production"]
        QReview & AReview --> Staging["🚀 Staging Port :8096 (develop2)"]
        Staging <-->|"🛑 HUMAN GATE 2: Live Visual Check & prod-authorize"| User
        User -->|"push to prod"| Prod["🏆 Production Port :8095 (master)"]
    end
```

---

## ⚡ 2. Autonomous Capabilities & Scaled Execution Matrix

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│ EXECUTION TIER MATRIX                                                                                  │
├────────────────────┬──────────────────────────────────┬────────────────────────────────────────────────┤
│ TIER               │ WORKLOAD SCOPE                   │ EXECUTION & AUDIT PROFILE                      │
├────────────────────┼──────────────────────────────────┼────────────────────────────────────────────────┤
│ ⚡ Tier S (Surgical)│ 1 repo, ≤ 3 files, bug / tweak   │ • Lead Agent in-place (no worktree delay)      │
│                    │                                  │ • RED ➔ GREEN reproduction test proof          │
│                    │                                  │ • 1x Adversarial Quality Audit                 │
├────────────────────┼──────────────────────────────────┼────────────────────────────────────────────────┤
│ 🛠️ Tier M (Crew)   │ 1 repo, multi-layer (API + UI)   │ • Parallel Backend + Frontend subagents        │
│                    │                                  │ • Chrome DevTools MCP visual & layout audit    │
│                    │                                  │ • Full Quality Audit + Formal Disposition      │
├────────────────────┼──────────────────────────────────┼────────────────────────────────────────────────┤
│ 🏛️ Tier L (Fleet)  │ 2+ repos (common-lib, pipelines) │ • Cross-repo git worktrees (worktree_manager)  │
│                    │                                  │ • Topologically sequenced dependency builds    │
│                    │                                  │ • Quality Audit + Enterprise Architecture (1k) │
└────────────────────┴──────────────────────────────────┴────────────────────────────────────────────────┘
```

---

## 🚦 3. The 2 Mandatory Human-in-the-Loop Governance Gates

Execution is strictly governed by **2 High-Signal Human Approval Gates**:

```
┌────────────────────────────────────────────────────────┬────────────────────────────────────────────────────────┐
│ HUMAN GATE                                             │ WHAT HAPPENS AT THIS GATE                              │
├────────────────────────────────────────────────────────┼────────────────────────────────────────────────────────┤
│ 🛑 GATE 1: Plan & Execution Tier Approval              │ HARD STOP: Zero code changes allowed until you review  │
│                                                        │ implementation_plan.md and respond "approved".         │
│                                                        │ Locks in Tier S/M/L on protocol_graph.py.              │
├────────────────────────────────────────────────────────┼────────────────────────────────────────────────────────┤
│ 🛑 GATE 2: Staging Visual Check & Production Promotion │ HARD STOP: Changes deployed to Staging (Port :8096).   │
│                                                        │ Execution halts for your live manual visual inspection.│
│                                                        │ Promotion to master strictly requires "push to prod".  │
└────────────────────────────────────────────────────────┴────────────────────────────────────────────────────────┘
```

---

## 🛡️ 4. Core System Invariants (The Non-Negotiables)

1. **Protocol Graph Single Source of Truth:** `scripts/protocol_graph.py` coordinates 100% of tasks.
2. **Canonical Absolute Skill Paths (Risk 2 Invariant):** All subagents in worktrees resolve skill runbooks via `C:/Coding/VSCode/Quant System/.agents/skills/...` to prevent context blindness.
3. **Mandatory In-Situ Reproduction Gate:** Bugs strictly require an isolated failing test (`red --test <path>`) before modifying source code, symmetrically proven green (`green`).
4. **Zero Unreviewed Merges:** Direct commits to `master` are blocked. Code must be visually validated on Staging `:8096` first.
