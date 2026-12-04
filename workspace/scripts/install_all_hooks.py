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
    """Generates the appropriate pre-commit hook script based on repo characteristics."""
    secret_gate = """echo "🔒 [0/pre-commit] Scanning staged files for plaintext secrets & credentials..."
(python "C:/Coding/VSCode/Quant System/scripts/check_secrets.py" || python3 "C:/Coding/VSCode/Quant System/scripts/check_secrets.py")
"""
    if repo_name == "quant-architecture":
        return f"""#!/bin/sh
# ==============================================================================
# Quant Architecture Pre-Commit Schema & Generated Docs Hook
# ==============================================================================
set -e

{secret_gate}
echo "🗺️  [pre-commit] Validating system-map.yaml schema and generated docs..."
(python "C:/Coding/VSCode/Quant System/scripts/system_map.py" check --schema-only || python3 "C:/Coding/VSCode/Quant System/scripts/system_map.py" check --schema-only)
"""

    if repo_name == "quant-pwa":
        return f"""#!/bin/sh
# ==============================================================================
# Quant PWA Pre-Commit Test Suite Hook
# ==============================================================================
set -e

{secret_gate}
echo "🔍 [1/4] Running Version Parity Check..."
(python3 scripts/bump_version.py --check || python scripts/bump_version.py --check)

echo "🧪 [2/4] Running Gateway Pytest Suite..."
(pytest gateway/tests/ || python -m pytest gateway/tests/ || python3 -m pytest gateway/tests/)

echo "🎨 [3/4] Running Settings Flow Modal DOM Tests..."
node frontend/tests/test_settings_flow_modal.js

echo "🎨 [4/4] Running Cockpit & Table DOM Tests..."
node frontend/tests/test_cockpit_view.js
node frontend/tests/test_vertical_table_ui.js

echo "✅ [pre-commit] All Quant PWA pre-commit gates passed successfully!"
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
