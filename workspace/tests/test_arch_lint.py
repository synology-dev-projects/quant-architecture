"""Unit tests for ENH-006 Architecture Lint Rules, Module Boundaries & Anti-Bloat Ratchet."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import arch_lint  # noqa: E402


def _write(base: Path, rel: str, content: str) -> Path:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _py_lines(n: int) -> str:
    return "\n".join(f"X_{i} = {i}" for i in range(n)) + "\n"


def _py_func(name: str, body_lines: int) -> str:
    body = "\n".join(f"    v_{i} = {i}" for i in range(body_lines))
    return f"def {name}():\n{body}\n    return 0\n"


def test_new_oversized_files_fail_caps(tmp_path: Path):
    _write(tmp_path, "app/big.py", _py_lines(401))
    _write(tmp_path, "frontend/src/big.js", "\n".join(f"const a{i} = {i};" for i in range(401)) + "\n")
    _write(tmp_path, "frontend/src/styles/big.css", "\n".join(f".c{i} {{ color: red; }}" for i in range(501)) + "\n")

    scan = arch_lint.scan_repo(tmp_path)
    violations, _ = arch_lint.evaluate_ratchet(scan, arch_lint.load_baseline(tmp_path))

    assert any("[FILE-CAP] app/big.py" in v for v in violations)
    assert any("[FILE-CAP] frontend/src/big.js" in v for v in violations)
    assert any("[FILE-CAP] frontend/src/styles/big.css" in v for v in violations)


def test_file_ratchet_allows_same_or_shrink_blocks_growth(tmp_path: Path):
    target = _write(tmp_path, "app/legacy.py", _py_lines(450))
    baseline = arch_lint.build_baseline(arch_lint.scan_repo(tmp_path), arch_lint.DEFAULT_LIMITS)
    (tmp_path / ".arch_baseline.json").write_text(json.dumps(baseline), encoding="utf-8")

    # Same size -> PASS
    violations, hints = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert violations == []
    assert hints == []

    # Shrunk -> PASS + shrink hint
    target.write_text(_py_lines(440), encoding="utf-8")
    violations, hints = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert violations == []
    assert any("app/legacy.py" in h and "450 -> 440" in h for h in hints)

    # Grew by +1 line over baseline -> FAIL
    target.write_text(_py_lines(451), encoding="utf-8")
    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[FILE-RATCHET] app/legacy.py" in v for v in violations)


def test_python_function_cap_and_ratchet(tmp_path: Path):
    target = _write(tmp_path, "app/mod.py", _py_func("long_fn", 65))
    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[FUNC-CAP] app/mod.py::long_fn" in v for v in violations)

    # Grandfather it, then verify flat passes and +1 line fails
    baseline = arch_lint.build_baseline(arch_lint.scan_repo(tmp_path), arch_lint.DEFAULT_LIMITS)
    (tmp_path / ".arch_baseline.json").write_text(json.dumps(baseline), encoding="utf-8")

    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert violations == []

    target.write_text(_py_func("long_fn", 66), encoding="utf-8")
    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[FUNC-RATCHET] app/mod.py::long_fn" in v for v in violations)


def test_router_to_router_boundary_and_grandfathering(tmp_path: Path):
    _write(tmp_path, "gateway/app/routers/alpha.py", "from app.routers.beta import helper\n")
    _write(tmp_path, "gateway/app/routers/beta.py", "def helper():\n    return 1\n")

    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[BOUNDARY:router-to-router] gateway/app/routers/alpha.py" in v for v in violations)

    # Grandfather existing import, then add a new forbidden import
    baseline = arch_lint.build_baseline(arch_lint.scan_repo(tmp_path), arch_lint.DEFAULT_LIMITS)
    (tmp_path / ".arch_baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert violations == []

    _write(tmp_path, "gateway/app/routers/gamma.py", "from .beta import helper\n")
    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[BOUNDARY:router-to-router] gateway/app/routers/gamma.py" in v for v in violations)

    # Valid parent imports (..core) MUST NOT false-positive
    _write(tmp_path, "gateway/app/routers/clean.py", "from ..core.auth import verify\nfrom ..schemas import Item\n")
    _write(tmp_path, "gateway/app/routers/fullpath.py", "from gateway.app.routers.beta import helper\n")
    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert not any("clean.py" in v for v in violations)
    assert any("[BOUNDARY:router-to-router] gateway/app/routers/fullpath.py" in v for v in violations)


def test_multiline_js_imports_nested_python_funcs_and_path_traversal(tmp_path: Path):
    # Multi-line JS import and block comments
    _write(
        tmp_path,
        "frontend/src/tabs/multi_view.js",
        "/* import { ignored } from './fake.js'; */\nimport {\n  foo,\n  bar,\n} from './cockpit_view.js?v=5';\n",
    )
    # Function nested inside if-block exceeding 60 lines
    body = "\n".join(f"        x_{i} = {i}" for i in range(62))
    _write(tmp_path, "app/cond.py", f"if True:\n    def hidden_long():\n{body}\n        return 1\n")

    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[BOUNDARY:tab-to-tab] frontend/src/tabs/multi_view.js" in v and "./cockpit_view.js" in v for v in violations)
    assert not any("./fake.js" in v for v in violations)
    assert any("[FUNC-CAP] app/cond.py::hidden_long" in v for v in violations)

    # Out-of-repo --files path traversal must be safely ignored (no ValueError crash)
    outside = tmp_path.parent / "outside_probe.py"
    outside.write_text("X = 1\n", encoding="utf-8")
    try:
        files = arch_lint.collect_files(tmp_path, ["../outside_probe.py"])
        assert files == []
    finally:
        outside.unlink(missing_ok=True)

    # CLI returns exit code 1 on violations
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "arch_lint.py"), "--repo", str(tmp_path), "--no-external"],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 1


def test_tab_to_tab_boundary_exemptions_and_slices(tmp_path: Path):
    # tab_manager.js orchestrator is allowed to import tabs
    _write(tmp_path, "frontend/src/tabs/tab_manager.js", "import { init } from './cockpit_view.js?v=12';\n")
    # Intra-slice import inside tabs/levels/ is allowed
    _write(tmp_path, "frontend/src/tabs/levels/view.js", "import { draw } from './render.js';\n")
    # Shared components/services imports are allowed
    _write(tmp_path, "frontend/src/tabs/cockpit_view.js", "import { api } from '../services/api.js';\n")

    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert violations == []

    # Direct sibling tab import is forbidden (query string stripped)
    _write(tmp_path, "frontend/src/tabs/flow_view.js", "import { x } from './cockpit_view.js?v=99';\n")
    # Cross-slice import from nested slice is forbidden
    _write(tmp_path, "frontend/src/tabs/levels/render.js", "import { y } from '../flow_view.js';\n")

    violations, _ = arch_lint.evaluate_ratchet(arch_lint.scan_repo(tmp_path), arch_lint.load_baseline(tmp_path))
    assert any("[BOUNDARY:tab-to-tab] frontend/src/tabs/flow_view.js" in v for v in violations)
    assert any("[BOUNDARY:tab-to-tab] frontend/src/tabs/levels/render.js" in v for v in violations)


def test_external_linters_skip_gracefully_when_absent(tmp_path: Path):
    js = _write(tmp_path, "frontend/src/ok.js", "export const x = 1;\n")
    with patch("arch_lint.shutil.which", return_value=None):
        violations, statuses = arch_lint.run_external_linters(tmp_path, [js])
    assert violations == []
    assert any(s["tool"] == "ruff" and s["status"] == "skipped" for s in statuses)
    assert any(s["tool"] == "node --check" and s["status"] == "skipped" for s in statuses)


def test_cli_json_output_and_exit_codes(tmp_path: Path):
    _write(tmp_path, "app/ok.py", "def ok():\n    return True\n")
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "arch_lint.py"), "--repo", str(tmp_path), "--no-external", "--json"],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0
    payload = json.loads(proc.stdout)
    assert payload["status"] == "passed"
    assert payload["violations_count"] == 0


def test_arch_lint_self_compliance():
    proc = subprocess.run(
        [
            sys.executable, str(ROOT_DIR / "scripts" / "arch_lint.py"),
            "--repo", str(ROOT_DIR),
            "--files", "scripts/arch_lint.py",
            "--no-external",
        ],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_repo_copies_match_canonical_script():
    canonical = (ROOT_DIR / "scripts" / "arch_lint.py").read_text(encoding="utf-8")
    for rel in ("quant-pwa/scripts/arch_lint.py", "common-lib/scripts/arch_lint.py"):
        candidate = ROOT_DIR / rel
        if candidate.exists():
            assert candidate.read_text(encoding="utf-8") == canonical, f"{rel} drifted from scripts/arch_lint.py"
