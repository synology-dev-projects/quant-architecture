---
name: bug
description: >-
  MANDATORY: Activate this skill whenever the user types /bug, /report-bug,
  reports a defect, or says 'I want to report a bug'. Enforces the 5-Step Bug
  Remediation Protocol on the deterministic Protocol Graph State Engine.
---

# 🛡️ Bug Reporting & Remediation Protocol (`/report-bug`, `/bug`)

Whenever the user reports a bug, defect, discrepancy, or unexpected behavior:

## Phase 0: Graph State Initialization (HARD GATE)
**Do NOT touch or modify any application source code yet.**

1. Initialize the defect on the deterministic state engine:
   ```bash
   # If at Staging / Production Gate:
   python scripts/protocol_graph.py staging-bug --name "<issue-slug>"
   
   # If no active workflow:
   python scripts/protocol_graph.py start --type bug --name "<issue-slug>"
   ```
2. Verify active node is `PHASE_0_INTAKE` or `PHASE_1_RED_GATE`:
   ```bash
   python scripts/protocol_graph.py status
   ```
3. Clarify exact expected vs. actual behavior.
4. Record plan approval:
   ```bash
   python scripts/protocol_graph.py plan-approve --tier S
   ```

## Phase 1: In-Situ Reproduction Gate (RED Gate)
1. Write a dedicated, isolated reproduction test:
   - Backend: `gateway/tests/test_reproduce_<issue>.py`
   - Frontend: `frontend/tests/test_reproduce_<issue>.js`
2. Execute and verify the RED state through the protocol graph:
   ```bash
   python scripts/protocol_graph.py red --test <test_path>
   ```
   **Invariant:** The test MUST fail (exit code != 0) with an authentic error trace reproducing the bug.

## Phase 2: Surgical Fix (Smallest Viable Diff)
1. Review the failing trace.
2. Apply the smallest viable diff to resolve the root cause under strict YAGNI.
3. Do not make speculative changes, refactors, or formatting churn.

## Phase 3: Symmetric Verification Gate (GREEN Gate)
1. Execute and verify the GREEN state through the protocol graph:
   ```bash
   python scripts/protocol_graph.py green
   ```
   **Invariant:** The reproduction test MUST now pass (exit code 0).
2. Run the full regression test suite (e.g. `pytest gateway/tests/`, `audit_layout.js`).

## Phase 4: Adversarial Audit Gate
1. Stage modified files and the reproduction test (`git add`).
2. Run the adversarial audit gate:
   ```bash
   python scripts/protocol_graph.py audit
   ```

## Phase 5: Staging Verification Gate (Manual Visual Check - HARD GATE 2)
1. Commit changes on `develop2`: `fix(<scope>): <description>`.
2. Push to `origin develop2` (Staging, port `:8096`).
3. Verify the fix in-situ on live staging environment:
   ```bash
   python scripts/protocol_graph.py staging-verify
   ```
4. **HALT FOR USER LIVE VISUAL CHECK**:
   - User verifies live fix on `http://192.168.1.68:8096/`.

## Phase 6: Production Promotion Gate (Rule 3 Protection)
1. **HALT.** Never push directly to `master`.
2. Prompt for explicit approval (`"approved"`, `"push to prod"`).
3. Authorize and promote:
   ```bash
   python scripts/protocol_graph.py prod-authorize
   python scripts/protocol_graph.py promote-prod
   python scripts/protocol_graph.py reset
   ```
