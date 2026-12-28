# 🧭 Quant System: Master Agent Directives & Project Memory

> **System Standard:** L8 Principal Agentic Engineering Hierarchy  
> **Active Development Branch:** `develop2` (Protected Sandbox)

---

## 1. Core Operating Principles
- **Strict YAGNI (Anti-Bloat):** Implement ONLY what is explicitly requested. Do not introduce speculative wrappers, unneeded utility classes, or unsolicited styling churn.
- **Smallest Viable Diff:** Strive for clean, minimal diffs that solve the root cause with zero collateral complexity.
- **Living System Map Reference First (Anti-Scanning Invariant):** ALWAYS read `quant-architecture/system-map.yaml` (or `quant-architecture/docs/FEATURE_MAP.md`) *first* during task intake, planning, or architecture lookups to locate exact repos, REST routes, MCP tools, and TimescaleDB tables. Never run exploratory multi-repo `Get-ChildItem` / `Select-String` scans when `system-map.yaml` already answers the boundary question.
- **Evidence-Based Answers (Zero Baseless Assumptions):** Always ground answers in concrete evidence (files, lines of code, test runs, or verified documentation). If and only if no direct evidence is available may assumptions be made, and in that event, you must explicitly disclose what was investigated (files inspected, queries run) before stating the assumption.
- **Protocol Graph Master Lifecycle (HARD INVARIANT):** `scripts/protocol_graph.py` is the single master state engine for 100% of tasks (`PHASE_0_INTAKE` through `PHASE_6_PRODUCTION_GATE`). All features, bugs, and enhancements progress through this deterministic graph.
- **Unified Plan & Execution Tier Gate (Human Gate 1 - HARD INVARIANT):** NO code changes (modifications, creations, or deletions to source code) are allowed before an explicit `implementation_plan.md` has been presented and explicitly approved by the user (`plan-approve`).
  - The plan bundles the task scope, exact file modifications, and the **Complexity Benchmark & Recommended Execution Tier (Tier S / Tier M / Tier L)**.
  - Zero code is touched until the user explicitly responds `"approved"` (or specifies an override tier).
- **Targeted Intake Triage:** Auto-infer Bug vs. Feature from context or ticket IDs (`BUG-*`, `FEAT-*`, `ENH-*`). Conduct an interactive Grill-Me interview only if requirements or failure symptoms are genuinely underspecified.
- **Mandatory Live Staging Visual Check & Production Promotion (Human Gate 2 - HARD INVARIANT):** NEVER merge or push code to `master` (Production) automatically. Code MUST first be deployed to `develop2` (Staging, port `:8096`), **verified green in GitHub Actions CI (`gh run list` / `python scripts/verify_fleet.py --branch develop2`)**, and presented to the user. Never declare a change "in staging" or "ready for prod" before confirming CI succeeded. Execution strictly HALTS for the user's manual visual inspection. Promotion to `master` strictly requires the user's explicit authorization (`"push to prod"`).
- **Mandatory Bug In-Situ Reproduction & Symmetric Verification Gate (HARD INVARIANT):** When resolving bugs, agents are **strictly forbidden from modifying application source code** until an isolated reproduction test (`tests/test_reproduce_<issue>.py`) is written and executed to produce a verified **RED (failing)** result (`protocol_graph.py red --test <path>`). After applying the minimal fix, re-run that exact test to verify **GREEN (passing)** (`protocol_graph.py green`) before running the regression suite.
- **Mandatory Chrome DevTools UI Verification Gate (HARD INVARIANT):** Whenever the frontend UI (HTML, CSS, JavaScript, components, views, modals, PWA assets) is modified or created, the agent **MUST use Chrome DevTools MCP tools** (`navigate_page`, `take_screenshot`, `evaluate_script`, `click`, etc.) to visually inspect and functionally verify the live UI in a real browser session before declaring work ready for staging.
- **Mandatory Browser Rule for Trading Edge Comparisons (HARD INVARIANT):** Whenever comparing Trading Edge data, agents **MUST use the browser** (`browser` subagent / Chrome DevTools MCP). The **only** exceptions are **Unusual Option Flow** data and **Quant Level (Quant LVL) SPX** data.
- **Zero-Lost Bugs Invariant (MANDATORY):** Any defect, bug, regression, or technical debt item identified that is NOT immediately fixed in the active turn MUST be logged immediately into `quant-architecture/tasks/BOARD.md` under `tasks/bugs/active/` or `tasks/enhancements/active/`.
- **NAS SSH Access:** Use `ssh synology` (`~/.ssh/config` -> `rachardv@192.168.1.68`, key `id_ed25519_synology`) to inspect Synology NAS files, container scripts, and logs directly.

---

## 2. Scaled Execution Engine (Tiers S, M, L)

The Multi-Agent Fleet is embedded directly inside Phase 2/3 (Build) and Phase 4 (Audit) of the Protocol Graph, dynamically scaled by task blast radius:

| Tier | Workload Scope | Execution Strategy (Phase 2/3) | Review & Audit Strategy (Phase 4) |
| :--- | :--- | :--- | :--- |
| **Tier S (Surgical)** | Single repo, $\le 3$ files, focused bug fix or small enhancement | **Solo Agent in-place:** Lead Agent implements directly without worktree overhead; passes unit/repro tests. | 1x `AdversarialQualityAuditor` diff review + `protocol_graph.py audit`. |
| **Tier M (Domain Crew)** | Single repo, multi-layer (FastAPI Gateway + PWA UI) | **Parallel Domain Crew:** Backend + Frontend subagents; Chrome DevTools MCP visual & layout audit (375/768/1280px). | Full `AdversarialQualityAuditor` audit + formal disposition matrix. |
| **Tier L (Full Fleet)** | Cross-repo (2+ repos, e.g. `common-lib` + pipelines + `quant-pwa`) | **Full Fleet with Isolated Worktrees:** Provisions worktrees (`worktree_manager.py`); sequences topological builds. | `AdversarialQualityAuditor` **AND** `EnterpriseArchitectureReviewer` (1,000 DAU & NAS RAM budgets). |

---

## 3. Golden Architectural Guardrails

### 🗄️ Database & Concurrency (TimescaleDB / Postgres / Oracle)
- **UUID Staging Tables:** ALWAYS append a random UUID suffix to temporary staging tables (`f"TMP_{table_name[:12]}_{uuid.uuid4().hex[:8]}".upper()`) in `oracle.py` to prevent race conditions during concurrent cron runs.
- **Connection Pools:** Reuse `@lru_cache` SQLAlchemy engine singletons; NEVER call `engine.dispose()` inside individual query functions.
- **Test Safety:** Unit and integration tests MUST NEVER write to or delete from production tables (`QUANT_LVL_DATA_TE`). Use mock connectors or dedicated test tables (`*_TEST`).

### ⚙️ Data Pipelines & Scrapers
- **Incremental Cutoffs:** Always compare `item_date > cutoff_date` directly without adding day offsets (`+ timedelta(days=1)` is strictly forbidden).
- **Regex Precision:** Numerical strike/price regexes must support 2 to 6 digits (`\d{2,6}(?:\.\d+)?`) to accommodate stocks, ETFs, and indices.
- **Attachment Resilience:** If an attachment download fails, preserve the existing HTML body text instead of overwriting with `None`.
- **Non-Trading Days:** When no new posts or bars exist on weekends or holidays, exit cleanly with `code 0` (prevent false-alarm cron failures).

### ⚡ Backend & APIs (`gexdex-api` & Gateway)
- **Distributed Tracing (`tr-xxxxxx`):** Every chat request MUST generate a unique 6-character trace ID (`tr-{token_hex(3)}`) that prefixes all log lines and is returned in headers (`X-Trace-ID`) and `event: metrics` SSE payload.
- **In-Memory Diagnostic Logging:** The Gateway must maintain an in-memory `_RingBufferHandler` capturing the last 200 logs accessible via `GET /api/diagnostics/logs` for remote debugging without SSH.
- **Split-Model Routing Invariant:** Single-ticker lookups MUST route to Tier 1 (`gemini-3.5-flash-lite`, `budget=0`, omitting `thinking_config`), while multi-source macro synthesis routes to Tier 2 (`gemini-3.7-flash`, `budget=512`).
- **Asymmetric Payload Separation:** Large arrays (40KB strike distributions) must be pushed directly to client Canvas over SSE (`tool_ui` event), while returning a compact ~150-token quantitative summary to the LLM.
- **Rule 5 Strict Completeness:** Models MUST output an explicit breakdown row for EVERY requested ticker in batch queries without exception.
- **DTE / Gamma Math:** Ensure timezone localization handles naive and aware timestamps properly (`exp_date.tz_localize(timezone.utc) - now_dt`) before extracting `.days`.
- **Native Streaming:** Use native `chat.send_message_stream()` in the PWA Gateway for sub-300ms mobile Time-To-First-Token.
- **Authentication:** All microservice endpoints must enforce constant-time API key comparisons (`secrets.compare_digest`). Fail closed if `API_KEY` is missing.
- **CORS:** Explicitly whitelist trusted origins; never combine `allow_origins=["*"]` with `allow_credentials=True`.

### 📱 Clients & Bots
- **Discord Limits:** Always chunk long responses into $\le 1900$-character batches. Never leak internal microservice IPs or stack traces to chat.
- **DOM ID Sync:** In `quant-pwa`, keep `lightbox.js` element IDs strictly synchronized with `index.html` (`lightboxOverlay` and `lightboxImg`).

### 🛡️ Subprocess & Language Server IPC Protection
- **Bounded Pytest Execution:** Always run pytest with bounded failure and output flags:
  `pytest -q --tb=short --maxfail=3`
- **Output Pagination & Head/Tail Caps:** Never dump unbounded terminal logs or dataframes to stdout. Cap line counts (`| Select-Object -First 30`, `head -n 50`, `--tail 50`) to prevent language server IPC deadlocks and `exit code 2` buffer panics.

---

## 4. Master Promotion & Living Documentation Protocol
- **Zero-Critical-Defects & Reviewer Dealbreaker Policy (HARD GATE):** Under NO CIRCUMSTANCES may any code promotion, PR, or deployment proceed to staging or `master` if an unresolved 🔴 **CRITICAL** flag or architectural dealbreaker exists from **ANY** reviewer. All reviewer dealbreakers and critical flags are non-negotiable **BLOCKERS**.
- **Reviewer Dealbreaker Bug Remediation Trigger (HARD INVARIANT):** Whenever ANY reviewer flags a dealbreaker during the cycle, workflow state transitions immediately to `BLOCKED` and automatically spawns the **Bug Remediation Protocol** (via `python scripts/protocol_graph.py reviewer-dealbreaker --name <issue> --reviewer <role>`).
- **Deterministic Secret Scanning Gate:** All repositories enforce automated pre-commit secret scanning via `scripts/check_secrets.py`. Prior to any release cycle completion or master promotion, agents MUST execute `python scripts/check_secrets.py --all` to guarantee zero secrets exist in tracked files.
- **Staging Validation Gate:** All changes must be deployed and validated in the develop staging containers (`develop2` on ports `:8091`/`:8096`) before merging to `master`.
- **Production-Only Master Architecture Sync (HARD RULE):** The `quant-architecture` **`master`** branch is **ONLY updated and pushed when code is promoted to Production (`master` / `prod`)**. During everyday sandbox development, `quant-architecture` **`develop2`** is used as the live multi-machine sync branch for `tasks/BOARD.md`, tickets, `system-map.yaml`, `docs/FEATURE_MAP.md`, and mirrored root assets (`workspace/`).
- **Automated Multi-Machine Workspace Sync (`ENH-004`):** On the first turn of any fresh chat session, run `python scripts/sync_workspace.py pull` (fast-skips if synced within 5 minutes; safely skips dirty repos). Upon feature completion (`protocol_graph.py promote-prod` / `reset`) or `/handoff`, `python scripts/sync_workspace.py push` automatically mirrors allowlisted root assets into `quant-architecture/workspace/` and pushes `quant-architecture` to `origin/develop2`.
- **Mandatory Living Documentation Updates:** EVERY TIME code is promoted or merged into `master`, agents MUST automatically update the architecture documentation in `docs/` (`ARCHITECTURE_OVERVIEW.md`, `DATABASE_AND_DATA_MODELS.md`, etc.), update `entry_files` and 1-line `invariants` (max 7 per feature) for the touched feature in `quant-architecture/system-map.yaml`, update `quant-architecture/tasks/BOARD.md`, and push `quant-architecture` to `origin master`.
- **Metadata Single Source of Truth (SSOT) Invariant:** Root `.agents/` is the sole authority for agent skills and rules; `quant-architecture/tasks/BOARD.md` is the sole authority for backlog tasks; root `HANDOFF.md` tracks active session state; `quant-architecture/docs/` is the sole authority for production architecture contracts.
