#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scripts/test_hygiene_audit.py - Automated Test Bloat & Rot Guard (ENH-010).

Zero external dependencies (stdlib only).
Checks:
  FAIL-CLOSED (exit 1):
    - Stray test files outside canonical roots (e.g. quant-pwa/tests/*)
    - Duplicate test filenames across canonical test dirs
    - Broken relative JS imports inside frontend/tests/*.js
    - Dead `from app.<mod>` / `import app.<mod>` references inside gateway/tests/*.py
  WARN-ONLY (advisory output, exit 0):
    - Stale mock patch targets (app.engine.service.<moved_attr>, app.routers.quant_levels_status.<attr>)
    - Standalone test_reproduce_* sprawl counts
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

JS_REL_IMPORT_RE = re.compile(r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"](\.[^'"]+)['"]""")
STALE_PATCH_RE = re.compile(
    r"""patch\(\s*['"](app\.engine\.service\.(?:extract_raw_data|convert_raw_to_df|generate_gexdex_chart|get_shared_config|get_shared_session|fetch_raw_data_for_ticker|_is_rth_options_open|_load_ibkr_chain_cache|_save_ibkr_chain_cache|_fetch_ibkr_gateway_strike_distribution|_resolve_overnight_spot|_try_db_cache_dynamic_bsm|_build_bsm_strike_distribution|_trigger_ibkr_bg_refresh)|app\.routers\.quant_levels_status\.(?:postgres|load_config|get_batch_quotes|_get_session_close))['"]"""
)


def _check_stray_and_duplicate_tests(repo: Path) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []

    stray_dir = repo / "tests"
    if (repo / "gateway" / "tests").is_dir() and stray_dir.is_dir():
        for entry in sorted(stray_dir.iterdir()):
            if entry.is_file() and (entry.name.startswith("test_") or entry.name.endswith(".js")):
                errors.append(f"STRAY_TEST: {entry.relative_to(repo).as_posix()} (move to frontend/tests/ or gateway/tests/)")

    seen: Dict[str, List[str]] = {}
    for rel_dir in ("frontend/tests", "gateway/tests", "tests"):
        d = repo / rel_dir
        if not d.is_dir():
            continue
        for entry in sorted(d.iterdir()):
            if entry.is_file() and entry.suffix in {".py", ".js"} and entry.name != "run_all.js":
                seen.setdefault(entry.name, []).append(entry.relative_to(repo).as_posix())

    for fname, paths in sorted(seen.items()):
        if len(paths) > 1:
            errors.append(f"DUPLICATE_TEST: '{fname}' appears in multiple dirs: {', '.join(paths)}")

    return errors, warnings


def _module_exists(gateway_root: Path, dotted: str) -> bool:
    parts = dotted.split(".")
    if not parts or parts[0] != "app":
        return True
    base = gateway_root.joinpath(*parts)
    if base.with_suffix(".py").is_file() or (base / "__init__.py").is_file() or base.is_dir():
        return True
    if len(parts) > 1:
        parent = gateway_root.joinpath(*parts[:-1])
        if parent.with_suffix(".py").is_file() or (parent / "__init__.py").is_file():
            return True
    return False


def _check_python_tests(repo: Path) -> Tuple[List[str], List[str], int]:
    errors: List[str] = []
    warnings: List[str] = []
    repro_count = 0

    gateway_root = repo / "gateway"
    test_dirs = [d for d in (repo / "gateway" / "tests", repo / "tests") if d.is_dir()]
    for test_dir in test_dirs:
        is_gateway_tests = test_dir == gateway_root / "tests"
        for py_file in sorted(test_dir.glob("test_*.py")):
            rel = py_file.relative_to(repo).as_posix()
            if "repro" in py_file.stem.lower():
                repro_count += 1
            src = py_file.read_text(encoding="utf-8-sig", errors="replace")

            for m in STALE_PATCH_RE.finditer(src):
                warnings.append(f"STALE_PATCH: {rel} patches shim '{m.group(1)}'")

            if is_gateway_tests:
                try:
                    tree = ast.parse(src, filename=str(py_file))
                except SyntaxError as exc:
                    errors.append(f"SYNTAX_ERROR: {rel}: {exc}")
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
                        if not _module_exists(gateway_root, node.module):
                            errors.append(f"DEAD_IMPORT: {rel}:{node.lineno} imports missing module '{node.module}'")
                    elif isinstance(node, ast.Import):
                        for alias in node.names:
                            if alias.name.startswith("app.") and not _module_exists(gateway_root, alias.name):
                                errors.append(f"DEAD_IMPORT: {rel}:{node.lineno} imports missing module '{alias.name}'")

    return errors, warnings, repro_count


def _check_frontend_js_tests(repo: Path) -> Tuple[List[str], List[str], int]:
    errors: List[str] = []
    warnings: List[str] = []
    repro_count = 0

    fe_tests = repo / "frontend" / "tests"
    if not fe_tests.is_dir():
        return errors, warnings, repro_count

    for js_file in sorted(fe_tests.glob("*.js")):
        if js_file.name == "run_all.js":
            continue
        rel = js_file.relative_to(repo).as_posix()
        if "repro" in js_file.stem.lower():
            repro_count += 1
        src = js_file.read_text(encoding="utf-8", errors="replace")
        for m in JS_REL_IMPORT_RE.finditer(src):
            target = m.group(1)
            resolved = (js_file.parent / target).resolve()
            if not (resolved.is_file() or resolved.with_suffix(".js").is_file() or (resolved / "index.js").is_file()):
                errors.append(f"DEAD_JS_IMPORT: {rel} imports missing '{target}'")

    return errors, warnings, repro_count


def audit_repo(repo_path: Path) -> Dict[str, object]:
    repo = repo_path.resolve()
    errors: List[str] = []
    warnings: List[str] = []

    s_err, s_warn = _check_stray_and_duplicate_tests(repo)
    p_err, p_warn, py_repro = _check_python_tests(repo)
    j_err, j_warn, js_repro = _check_frontend_js_tests(repo)

    errors.extend(s_err + p_err + j_err)
    warnings.extend(s_warn + p_warn + j_warn)

    return {
        "repo": repo.name,
        "status": "fail" if errors else "pass",
        "error_count": len(errors),
        "warning_count": len(warnings),
        "repro_files": {"python": py_repro, "javascript": js_repro, "total": py_repro + js_repro},
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Audit repository test hygiene (ENH-010)")
    parser.add_argument("--repo", default="quant-pwa", help="Repository path to audit (default: quant-pwa)")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    result = audit_repo(Path(args.repo))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"=== TEST HYGIENE AUDIT: {result['repo']} ({result['status'].upper()}) ===")
        repro = result["repro_files"]
        print(f"  Repro sprawl (advisory): {repro['total']} files (py={repro['python']}, js={repro['javascript']})")
        for w in result["warnings"]:
            print(f"  [WARN]  {w}")
        for e in result["errors"]:
            print(f"  [ERROR] {e}")
        if not result["errors"] and not result["warnings"]:
            print("  [OK] Zero errors, zero warnings.")

    return 1 if result["error_count"] else 0


if __name__ == "__main__":
    sys.exit(main())
