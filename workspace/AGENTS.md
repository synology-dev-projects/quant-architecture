# Quant PWA - Workspace Architecture & Protocol Invariants

## Core Directives for All Agents & Engineers

1. **The Protocol Graph Master Lifecycle**:
   - `scripts/protocol_graph.py` is the single master state engine for 100% of tasks (`PHASE_0_INTAKE` through `PHASE_6_PRODUCTION_GATE`).
   - Multi-Agent Orchestration is embedded inside the graph as the **Execution Engine** (Tier S, Tier M, Tier L) based on task blast radius:
     * **Tier S (Surgical / Solo Track)**: Single repo, $\le 3$ files, focused bug fix or tweak. Lead Agent implements in-place; 1x `AdversarialQualityAuditor` check.
     * **Tier M (Domain Crew Track)**: Single repo, multi-layer (FastAPI + PWA UI). Parallel Backend + Frontend subagents; Chrome DevTools MCP visual checks; `AdversarialQualityAuditor` audit.
     * **Tier L (Full Fleet Track)**: Cross-repo (2+ repos). Isolated git worktrees (`scripts/worktree_manager.py`); Multi-Repo Fleet CI; `AdversarialQualityAuditor` and `EnterpriseArchitectureReviewer` audits.

2. **Mandatory In-Situ Reproduction Gate (RED Gate)**:
   - For any defect, bug, or unexpected behavior, you are strictly forbidden from editing application source code until you have written an isolated test (`tests/test_reproduce_<issue>.py` or `tests/test_reproduce_<issue>.js`) and verified that it fails in the active environment with an authentic error trace (`python scripts/protocol_graph.py red --test <path>`).
   - Symmetric verification (GREEN Gate) requires re-executing the exact same test in the exact same environment to prove exit code 0 (`python scripts/protocol_graph.py green`).

3. **Streamlined Human-in-the-Loop (HITL) Checkpoints**:
   - **Gate 1 (Plan & Tier Approval - HARD STOP)**: Captain drafts `implementation_plan.md` bundling the task scope, exact file diffs, and recommended Execution Tier (S/M/L). Zero code touched until explicit user approval (`"approved"` / `python scripts/protocol_graph.py plan-approve --tier <S|M|L>`).
   - **Gate 2 (Live Staging :8096 Visual Check & Master Promotion - HARD STOP)**: Changes deployed to `develop2` (Staging, port `:8096`). **Before reporting a build as staged or ready for Gate 2 visual inspection / production promotion**, the agent MUST verify that GitHub Actions CI for ALL pushed repos on `develop2` completed with status `success` (`gh run list` / `python scripts/verify_fleet.py --branch develop2`). Never report a push as "ready on staging" while CI is still running or failed. Execution HALTS for user's manual visual inspection of the live site. Promotion to `master` strictly requires explicit human authorization (`"push to prod"` / `python scripts/protocol_graph.py prod-authorize`).

4. **Staging Defect Intercept Mandate**:
   - If an issue or defect is discovered on Staging (`:8096`) or at the Production Gate, immediately spawn a nested defect workflow (`python scripts/protocol_graph.py staging-bug --name "<issue>"`).
   - Never apply unverified or ad-hoc patches while a feature is at staging. All defects must satisfy the RED/GREEN/AUDIT gates and be verified on staging before production promotion is unlocked.

5. **AI Governance: Zero Trade Advice Policy**:
   - Absolutely NEVER provide trade recommendations, buy/sell signals, price targets, entry/exit levels, trade setups, or financial advice.
   - Deliver ONLY objective analysis of the quantitative options microstructure and flow data provided.

6. **AI Governance: ADHD-Friendly Brevity Policy**:
   - All AI analysis and Cockpit synthesis must be ultra-short, punchy, and scannable.
   - Use bolded metrics and short bullets (maximum 3 bullet points, e.g., Microstructure Snapshot).
   - Zero conversational fluff, zero wordy preambles, zero lengthy paragraphs. Deliver high-density insight digestible in < 10 seconds.

7. **Smallest Viable Diff (Strict YAGNI)**:
   - Patch ONLY the lines necessary to resolve the approved issue or feature.
   - Avoid speculative refactoring, formatting churn, or modifying unrelated files.

8. **Mandatory Canonical Skill Path Adherence (Risk 2 Invariant)**:
   - Every phase in `scripts/protocol_graph.py` binds to specialized engineering skill runbooks using absolute canonical paths (`C:/Coding/VSCode/Quant System/.agents/skills/...`). Subagents in isolated worktrees never suffer context blindness:
     * **Intake & Orchestration (`PHASE_0_INTAKE`)**: Read `quant-architecture/system-map.yaml` first to determine exact feature boundaries, affected repos, routes, and tables; follow `.agents/skills/captain-orchestrator/SKILL.md` for task scoping and blast-radius tier calculation.
     * **Reproduction Scaffolding (`PHASE_1_RED_GATE`)**: Follow `.agents/skills/repro-scaffolder/SKILL.md` for fast TDD reproduction, isolated mock fixtures, and failing assert verification.
     * **UI & PWA Frontend (`PHASE_2_SURGICAL_FIX` / `PHASE_3_EXECUTION`)**: Follow `.agents/skills/bloomberg-terminal-components/SKILL.md` for Bloomberg dark-theme tokens (`#0b0f19`, `#10b981`, `#fbbf24`), 44px minimum touch targets, and zero horizontal/vertical layout overflows.
     * **Database & Hypertables (`PHASE_2_SURGICAL_FIX` / `PHASE_3_EXECUTION`)**: Follow `.agents/skills/timescale-options-analytics/SKILL.md` for single-scan CTE queries, composite partial indexes, and explicit date casting.
     * **Streaming & FastAPI (`PHASE_2_SURGICAL_FIX` / `PHASE_3_EXECUTION`)**: Follow `.agents/skills/fastapi-sse-streaming/SKILL.md` for native `StreamingResponse`, `ReadableStream` client consumer loops, and keep-alive ping headers.
     * **Pre-Commit Code Audit (`PHASE_4_AUDIT`)**: Follow `.agents/skills/no-mistakes-reviewer/SKILL.md` for adversarial diff inspection across security, precision, concurrency, and test coverage.
     * **Staging & Docker Deployment (`PHASE_5_STAGING`)**: Follow `.agents/skills/docker/SKILL.md` (and `.agents/skills/synology-nas-guardian/SKILL.md`) for zero-bloat multi-stage Docker builds, strict `< 350MB` RAM budgets, and healthcheck watchdogs.
     * **Production Gate (`PHASE_6_PRODUCTION_GATE`)**: Follow `.agents/skills/architecture-review-agent/SKILL.md` for 1,000 DAU enterprise scalability validation.

9. **Quant Developer Cycle Skills (`/grill-me`, `/refactor-plan`, `/deslop`, `/handoff`)**:
   - **Intake & Scoping**: Trigger `/grill-me` on any non-trivial requirement to interview the user, clarify boundaries, and eliminate assumption-based slop before writing code.
   - **Architectural Refactoring**: Trigger `/refactor-plan` (`.agents/skills/refactor-plan/SKILL.md`) to freeze behavior with characterization tests and slice changes into independent, low-risk commits.
   - **Code Hygiene & Deslop**: Trigger `/deslop` (`.agents/skills/deslop/SKILL.md`) before committing to scrub narrative comments, inline single-caller wrappers, enforce Zero Trade Advice, and verify the full regression test suite.
   - **Context Compaction**: Trigger `/handoff` (`.agents/skills/handoff/SKILL.md`) at the end of a session or when context reaches >40k tokens to generate a clean-reset prompt for fresh sessions.

10. **Chat Lifecycle & Context Management**:
    - **Keep the Chat Open When**:
      * In the middle of an active debugging cycle or executing a protocol flow prior to Staging.
    - **Start a Fresh Chat (Trigger `/handoff`) When**:
      * You just promoted a feature to `master` and verified production.
      * The protocol state graph was reset (`python scripts/protocol_graph.py reset`).
      * Switching mental domains or context has generated massive terminal logs.
    - **Mandatory Proactive Handoff**: Whenever a feature/bug workflow reaches completion or `protocol_graph.py reset` is executed, proactively invoke `/handoff`, persist latest state into `HANDOFF.md`, and present the 1-sentence resume prompt.

11. **Metadata Single Source of Truth (SSOT) Invariant**:
    - **Agent Skills, Rules & Directives**: Root `.agents/` and root `AGENTS.md` / `GEMINI.md` are the sole authority.
    - **Active Tasks & Backlog**: `quant-architecture/tasks/BOARD.md` is the sole authority for all task tracking.
    - **Session Handoff**: Root `HANDOFF.md` is the sole authority for inter-session ground truth and quick-resume prompts.
    - **Production Architecture Contracts**: `quant-architecture/docs/` is the sole authority for as-built live system specifications, updated strictly upon production promotion to master.

12. **Mandatory Evidence-Based Answers Invariant**:
    - Every question must be answered using concrete evidence grounded in the codebase, telemetry, git history, or verified documentation.
    - Zero baseless assumptions: Only make assumptions when exhaustive evidence does not exist.
    - Negative Search Audit: Whenever falling back to an assumption or hypothesis due to absence of evidence, explicitly list all files, directories, logs, commands, or references inspected that yielded no result.

13. **Mandatory Multi-Machine Workspace Sync Invariant (`ENH-004`)**:
    - **Session-Start Sync**: On the first turn of any fresh chat session, run `python scripts/sync_workspace.py pull` to pull `quant-architecture` (`develop2`), restore mirrored root governance/context assets (`HANDOFF.md`, `.agents/`, `scripts/`, `AGENTS.md`, `GEMINI.md`), and pull clean fleet repos (fast-skips in `<50ms` if synced within 5 minutes; skips dirty repos with a warning).
    - **End-of-Feature & Handoff Sync**: Completing a feature (`protocol_graph.py promote-prod` / `reset`) or running `/handoff` automatically runs `python scripts/sync_workspace.py push` to regenerate `FEATURE_MAP.md`, mirror root assets into `quant-architecture/workspace/`, and push `quant-architecture` to `origin/develop2`.

14. **Mandatory Browser Rule for Trading Edge Comparisons (HARD INVARIANT)**:
    - Whenever comparing Trading Edge data, agents **MUST use the browser** (`browser` subagent / Chrome DevTools MCP).
    - **Only allowed exceptions:** **Unusual Option Flow** data and **Quant Level (Quant LVL) SPX** data. All other Trading Edge data comparisons must go through the browser.
