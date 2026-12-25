"""Regression tests enforcing ENH-007 Testing Strategy & CI/CD Placement invariants."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel_path: str) -> str:
    return (ROOT / rel_path).read_text(encoding="utf-8")


def test_frontend_run_all_uses_dynamic_discovery():
    src = _read(".worktrees/quant-pwa/ENH-007/frontend/tests/run_all.js") if (
        ROOT / ".worktrees/quant-pwa/ENH-007/frontend/tests/run_all.js"
    ).exists() else _read("quant-pwa/frontend/tests/run_all.js")
    assert "readdirSync" in src, "run_all.js must auto-discover test suites dynamically"
    assert "--files" in src, "run_all.js must support --files for Tier 1 changed-slice runs"


def test_quant_pwa_ci_runs_full_container_pytest():
    yml = _read(".worktrees/quant-pwa/ENH-007/.github/workflows/deploy.yml") if (
        ROOT / ".worktrees/quant-pwa/ENH-007/.github/workflows/deploy.yml"
    ).exists() else _read("quant-pwa/.github/workflows/deploy.yml")
    assert 'tests/ -m "not integration and not host_only"' in yml, (
        "quant-pwa Stage 3 CI must run full containerized pytest excluding integration & host_only"
    )


def test_common_lib_ci_runs_pytest_after_venv_fail_closed():
    yml = _read(".worktrees/common-lib/ENH-007/.github/workflows/deploy.yml") if (
        ROOT / ".worktrees/common-lib/ENH-007/.github/workflows/deploy.yml"
    ).exists() else _read("common-lib/.github/workflows/deploy.yml")
    venv_idx = yml.index("Update Project Virtualenv")
    gate_idx = yml.index("Run Fail-Closed Unit Test Gate")
    assert gate_idx > venv_idx, "common-lib pytest gate must execute AFTER .venv setup"
    assert "Skipping" not in yml[gate_idx:], "common-lib pytest gate must fail closed"
    assert 'python -m pytest tests/ -m "not integration and not host_only"' in yml[gate_idx:]


def test_install_all_hooks_has_no_hardcoded_user_path_and_is_tier1():
    src = _read("scripts/install_all_hooks.py")
    assert "C:/Coding/VSCode" not in src, "install_all_hooks.py must not hardcode stale machine paths"
    assert "ROOT_DIR.as_posix()" in src
    assert "run_all.js" in src


def test_merge_queue_invokes_run_all_js():
    src = _read("scripts/merge_queue.py")
    assert "run_all.js" in src, "merge_queue.py must run auto-discovered frontend/tests/run_all.js"


def test_agent_test_runner_removes_retired_repos_and_uses_run_all():
    src = _read("scripts/agent_test_runner.py")
    assert "discord-quant-bot" not in src
    assert "gexdex-api" not in src
    assert r"C:\Users\racha" not in src
    assert "tests/run_all.js" in src


def test_testing_strategy_doc_exists():
    doc = _read("quant-architecture/docs/TESTING_STRATEGY.md")
    assert "5-Tier Testing Lifecycle" in doc
    assert "host_only" in doc
