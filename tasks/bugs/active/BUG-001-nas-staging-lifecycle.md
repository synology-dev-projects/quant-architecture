---
id: BUG-001
type: Bug
title: NAS Non-Root SSH Docker Permission Guard
priority: P4
status: Active
components: [nas-infra]
impact: Low
effort: Low
target_release: v1.3.0
assignee: QuantFleetCommander
created: 2026-10-21
---

# [BUG-001] NAS Non-Root SSH Docker Permission Guard

## 🎯 Defect Description
Attempting to inspect containers or logs directly via non-root `ssh synology` (`rachardv`, uid 1026) fails with `permission denied while trying to connect to the Docker daemon socket at unix:///var/run/docker.sock` because `/var/run/docker.sock` is owned by `root:root` (`srw-rw----`).

> **Note (2026-12-25):** Downgraded from P2/High to P4/Low. Staging spin-up, master-promote teardown, and 60-attempt `:8096/api/health` probing with rollback are already handled automatically by `quant-pwa/.github/workflows/deploy.yml`. Only ad-hoc SSH `docker` CLI access remains affected.

## 🔍 Root Cause Analysis
`/var/run/docker.sock` on Synology DSM is restricted to `root:root` (`660`), and `rachardv` is not in a `docker` group with socket access.

## 🛠️ Surgical Remediation Plan
1. Grant `rachardv` non-interactive read/deploy access to Docker on Synology DSM (e.g., `docker` group or a scoped `sudoers` helper script) if ad-hoc SSH container inspection is needed beyond `GET /api/diagnostics/logs` and GitHub Actions.

## ✅ Acceptance Criteria
- [ ] `ssh synology "docker ps"` succeeds without `permission denied`.
