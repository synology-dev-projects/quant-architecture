#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quant System - Multi-Repository Git Hooks Installer
Standardizes pre-commit test execution and enforces Rule 3 (blocking direct push to master)
across all 8 Quant System repositories.
"""

import os
import stat
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

PRE_PUSH_SCRIPT = """#!/bin/sh
# ==============================================================================
# Quant System Pre-Push Hook: Rule 3 Protection
# Prohibits direct push to 'master' branch across all repositories.
# ==============================================================================

remote="$1"
url="$2"

z40="0000000000000000000000000000000000000000"

while read local_ref local_sha remote_ref remote_sha
do
    if [ "$remote_ref" = "refs/heads/master" ]; then
        echo ""
        echo "🛑 =================================================================="
        echo "   [GIT PUSH REJECTED] Direct push to 'master' is blocked by Rule 3!"
        echo "   Master branch changes strictly require human approval & PR workflow."
        echo "   Please push your branch to 'develop' or a feature branch."
        echo "=================================================================="
        echo ""
        exit 1
    fi
done

exit 0
"""


def generate_pre_commit_script(repo_name: str, repo_dir: Path) -> str:
    """Generates a fast Tier 1 pre-commit hook script using dynamic workspace paths."""
    root_posix = ROOT_DIR.as_posix()
    secret_gate = f"""echo "🔒 [0/pre-commit] Scanning staged files for plaintext secrets & credentials..."
(python "{root_posix}/scripts/check_secrets.py" || python3 "{root_posix}/scripts/check_secrets.py")
"""
    if repo_name == "quant-architecture":
        return f"""#!/bin/sh
# ==============================================================================
# Quant Architecture Pre-Commit Schema & Generated Docs Hook
# ==============================================================================
set -e

{secret_gate}
echo "🗺️  [pre-commit] Validating system-map.yaml schema and generated docs..."
(python "{root_posix}/scripts/system_map.py" check --schema-only || python3 "{root_posix}/scripts/system_map.py" check --schema-only)
"""

    if repo_name == "quant-pwa":
        return r"""#!/bin/sh
# ==============================================================================
# Quant PWA Tier 1 Fast Pre-Commit Hook (changed-slice only)
# Full offline suites run in scripts/merge_queue.py and GitHub Actions CI.
# ==============================================================================
set -e

""" + secret_gate + r"""
echo "🏛️ [0.5/3] Running Architecture Lint & Anti-Bloat Ratchet..."
if python --version >/dev/null 2>&1; then PY_BIN="python"; else PY_BIN="python3"; fi
"$PY_BIN" scripts/arch_lint.py --repo .

echo "🔍 [1/3] Running Version Parity Check..."
"$PY_BIN" scripts/bump_version.py --check

STAGED_FILES=$(git diff --cached --name-only --diff-filter=ACM)

CHANGED_PY_TESTS=$(echo "$STAGED_FILES" | grep -E '^gateway/tests/test_.*\.py$' || true)
if [ -n "$CHANGED_PY_TESTS" ]; then
    echo "🧪 [2/3] Running changed gateway pytest slice..."
    (python -m pytest $CHANGED_PY_TESTS -q --tb=short --maxfail=3 || python3 -m pytest $CHANGED_PY_TESTS -q --tb=short --maxfail=3)
else
    echo "ℹ️  [2/3] No staged gateway test files; full suite runs in merge_queue/CI."
fi

FRONTEND_CHANGED=$(echo "$STAGED_FILES" | grep -E '^frontend/' || true)
if [ -n "$FRONTEND_CHANGED" ]; then
    if command -v node >/dev/null 2>&1; then
        CHANGED_JS_TESTS=$(echo "$STAGED_FILES" | grep -E '^frontend/tests/(test_.*|audit_layout)\.js$' | tr '\n' ',' || true)
        if [ -n "$CHANGED_JS_TESTS" ]; then
            echo "🎨 [3/3] Running changed frontend DOM test slice..."
            node frontend/tests/run_all.js --files "$CHANGED_JS_TESTS"
        else
            echo "🎨 [3/3] Running auto-discovered frontend DOM suite..."
            node frontend/tests/run_all.js
        fi
    else
        echo "⚠️  [3/3] node not found locally; frontend DOM suite enforced in GitHub Actions Stage 1."
    fi
else
    echo "ℹ️  [3/3] No staged frontend changes."
fi

echo "✅ [pre-commit] Quant PWA Tier 1 fast pre-commit passed!"
"""
    elif repo_name == "common-lib":
        return f"""#!/bin/sh
# ==============================================================================
# common-lib Pre-Commit Architecture & Test Hook
# ==============================================================================
set -e

{secret_gate}
echo "🏛️ [1/2] Running Architecture Lint & Anti-Bloat Ratchet..."
if python --version >/dev/null 2>&1; then PY_BIN="python"; else PY_BIN="python3"; fi
"$PY_BIN" scripts/arch_lint.py --repo .

echo "🧪 [2/2] Running Pytest Suite for common-lib..."
(pytest tests/ -v || python -m pytest tests/ -v || python3 -m pytest tests/ -v)

echo "✅ [pre-commit] All common-lib pre-commit gates passed!"
"""
    elif (repo_dir / "tests").is_dir():
        return f"""#!/bin/sh
# ==============================================================================
# {repo_name} Pre-Commit Test Hook
# ==============================================================================
set -e

{secret_gate}
echo "🧪 [pre-commit] Running Pytest Suite for {repo_name}..."
(pytest tests/ -v || python -m pytest tests/ -v || python3 -m pytest tests/ -v)

echo "✅ [pre-commit] All unit tests passed for {repo_name}!"
"""
    else:
        return f"""#!/bin/sh
# ==============================================================================
# {repo_name} Pre-Commit Hook
# ==============================================================================
set -e

{secret_gate}
if [ -d "tests" ]; then
    echo "🧪 [pre-commit] Running Pytest Suite for {repo_name}..."
    (pytest tests/ -v || python -m pytest tests/ -v || python3 -m pytest tests/ -v)
else
    echo "ℹ️  [pre-commit] No unit tests configured for {repo_name}. Ready to commit."
fi
"""


def make_executable(filepath: Path):
    """Adds execute permissions to a file across platforms."""
    st = os.stat(filepath)
    os.chmod(filepath, st.st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def install_hooks():
    print("=" * 70)
    print("  QUANT SYSTEM: INSTALLING GIT HOOKS ACROSS ALL REPOSITORIES")
    print(f"  Root: {ROOT_DIR}")
    print("=" * 70)

    installed_repos = []
    skipped_repos = []

    # Find all subdirectories containing .git
    for item in sorted(ROOT_DIR.iterdir()):
        if item.is_dir() and (item / ".git").is_dir():
            repo_name = item.name
            hooks_dir = item / ".git" / "hooks"
            hooks_dir.mkdir(parents=True, exist_ok=True)

            pre_commit_path = hooks_dir / "pre-commit"
            pre_push_path = hooks_dir / "pre-push"

            # 1. Write pre-commit hook
            pre_commit_content = generate_pre_commit_script(repo_name, item)
            with open(pre_commit_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(pre_commit_content)
            make_executable(pre_commit_path)

            # 2. Write pre-push hook (Rule 3 enforcement)
            with open(pre_push_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(PRE_PUSH_SCRIPT)
            make_executable(pre_push_path)

            print(f"  [OK] [{repo_name:<30}] -> Installed pre-commit & pre-push hooks")
            installed_repos.append(repo_name)
        elif item.is_dir() and not item.name.startswith("."):
            skipped_repos.append(item.name)

    print("=" * 70)
    print(f"  HOOK INSTALLATION COMPLETE: {len(installed_repos)} REPOSITORIES CONFIGURED")
    for r in installed_repos:
        print(f"    * {r}")
    if skipped_repos:
        print(f"  Non-git directories skipped ({len(skipped_repos)}): {', '.join(skipped_repos)}")
    print("=" * 70)


if __name__ == "__main__":
    install_hooks()
