"""Unit tests for scripts/test_hygiene_audit.py (ENH-010)."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hygiene_audit as tha  # noqa: E402


def test_detects_stray_and_duplicate_tests(tmp_path: Path):
    (tmp_path / "gateway" / "tests").mkdir(parents=True)
    (tmp_path / "frontend" / "tests").mkdir(parents=True)
    (tmp_path / "tests").mkdir(parents=True)
    (tmp_path / "frontend" / "tests" / "test_alpha.js").write_text("", encoding="utf-8")
    (tmp_path / "tests" / "test_alpha.js").write_text("", encoding="utf-8")

    result = tha.audit_repo(tmp_path)
    assert result["status"] == "fail"
    assert any("STRAY_TEST" in e for e in result["errors"])
    assert any("DUPLICATE_TEST" in e for e in result["errors"])


def test_detects_dead_python_and_js_imports(tmp_path: Path):
    gw_tests = tmp_path / "gateway" / "tests"
    fe_tests = tmp_path / "frontend" / "tests"
    (tmp_path / "gateway" / "app").mkdir(parents=True)
    gw_tests.mkdir(parents=True)
    fe_tests.mkdir(parents=True)

    (gw_tests / "test_dead.py").write_text("from app.nonexistent_mod import foo\n", encoding="utf-8")
    (fe_tests / "test_dead.js").write_text("import { x } from '../src/missing.js';\n", encoding="utf-8")

    result = tha.audit_repo(tmp_path)
    assert result["status"] == "fail"
    assert any("DEAD_IMPORT" in e for e in result["errors"])
    assert any("DEAD_JS_IMPORT" in e for e in result["errors"])


def test_warns_only_on_stale_patch_and_counts_repros(tmp_path: Path):
    gw_tests = tmp_path / "gateway" / "tests"
    (tmp_path / "gateway" / "app" / "engine").mkdir(parents=True)
    (tmp_path / "gateway" / "app" / "engine" / "service.py").write_text("", encoding="utf-8")
    gw_tests.mkdir(parents=True)
    (gw_tests / "test_reproduce_sample.py").write_text(
        'from unittest.mock import patch\npatch("app.engine.service.extract_raw_data")\n',
        encoding="utf-8",
    )

    result = tha.audit_repo(tmp_path)
    assert result["status"] == "pass"
    assert result["repro_files"]["python"] == 1
    assert any("STALE_PATCH" in w for w in result["warnings"])


def test_live_quant_pwa_passes_test_hygiene_audit():
    result = tha.audit_repo(ROOT / "quant-pwa")
    assert result["status"] == "pass", f"Unexpected hygiene errors: {result['errors']}"
