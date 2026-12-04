#!/usr/bin/env python3
"""
Quant System Master Agent Test Runner & Verification Harness
Orchestrates deterministic unit test suites, live integration/scraper test suites,
Node.js DOM tests, and gateway/PWA smoke test probes across all repositories.
"""

import sys
import os
import time
import argparse
import subprocess
import shutil
import re
from pathlib import Path
from typing import List, Dict, Any, Optional

# Ensure UTF-8 output handling on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Root directory of the Quant System workspace
ROOT_DIR = Path(__file__).resolve().parent.parent


def get_python_executable() -> str:
    """Finds a python executable that has pytest and fastapi installed."""
    candidates = [
        r"C:\Users\racha\AppData\Local\Programs\Python\Python313\python.exe",
        sys.executable,
        shutil.which("python3"),
        shutil.which("python"),
        shutil.which("py")
    ]
    for cand in candidates:
        if cand and os.path.exists(cand):
            try:
                res = subprocess.run([cand, "-c", "import pytest, fastapi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if res.returncode == 0:
                    return cand
            except Exception:
                continue
    for cand in candidates:
        if cand and os.path.exists(cand):
            try:
                res = subprocess.run([cand, "-c", "import pytest"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if res.returncode == 0:
                    return cand
            except Exception:
                continue

    pytest_path = shutil.which("pytest")
    if pytest_path:
        scripts_dir = Path(pytest_path).parent
        py_in_root = scripts_dir.parent / "python.exe"
        if py_in_root.exists():
            return str(py_in_root)

    return sys.executable


PYTHON_EXE = get_python_executable()


class TestResult:
    def __init__(
        self,
        name: str,
        repo: str,
        test_type: str,
        passed: bool,
        elapsed_ms: float,
        pass_count: int = 0,
        fail_count: int = 0,
        skip_count: int = 0,
        total_count: int = 0,
        output: str = "",
        error_msg: str = ""
    ):
        self.name = name
        self.repo = repo
        self.test_type = test_type
        self.passed = passed
        self.elapsed_ms = elapsed_ms
        self.pass_count = pass_count
        self.fail_count = fail_count
        self.skip_count = skip_count
        self.total_count = total_count
        self.output = output
        self.error_msg = error_msg


def parse_pytest_output(output: str) -> tuple[int, int, int, int]:
    """Extract (passed, failed, skipped/deselected, total) from pytest output."""
    passed = 0
    failed = 0
    skipped = 0

    m_pass = re.search(r'(\d+)\s+passed', output)
    if m_pass:
        passed = int(m_pass.group(1))

    m_fail = re.search(r'(\d+)\s+failed', output)
    if m_fail:
        failed += int(m_fail.group(1))

    m_err = re.search(r'(\d+)\s+errors?', output)
    if m_err:
        failed += int(m_err.group(1))

    m_skip = re.search(r'(\d+)\s+(?:deselected|skipped)', output)
    if m_skip:
        skipped = int(m_skip.group(1))

    total = passed + failed
    return passed, failed, skipped, total


def parse_node_test_output(output: str) -> tuple[int, int, int, int]:
    """Extract (passed, failed, skipped, total) from Node test output."""
    m = re.search(r'(\d+)\s+PASSED,\s*(\d+)\s+FAILED', output, re.IGNORECASE)
    if m:
        passed = int(m.group(1))
        failed = int(m.group(2))
        return passed, failed, 0, passed + failed

    # Count pass / fail occurrences
    pass_matches = len(re.findall(r'(?:✓|√|\bPASS\b|\bPASSED\b)', output))
    fail_matches = len(re.findall(r'(?:✗|×|\bFAIL\b|\bFAILED\b)', output))
    if "SETTINGS MODAL TESTS PASSED" in output:
        p_count = len(re.findall(r'PASS:', output))
        if p_count > 0:
            return p_count, 0, 0, p_count
        return 10, 0, 0, 10

    if pass_matches > 0 or fail_matches > 0:
        return pass_matches, fail_matches, 0, pass_matches + fail_matches

    return (1, 0, 0, 1) if "PASS" in output else (0, 1, 0, 1)


def parse_smoke_output(output: str) -> tuple[int, int, int, int]:
    """Extract probe metrics from smoke_test.py output."""
    m_all = re.search(r'ALL\s+(\d+)/(\d+)\s+ENDPOINTS RETURNED 200 OK', output)
    if m_all:
        passed = int(m_all.group(1))
        total = int(m_all.group(2))
        return passed, 0, 0, total

    m_fail = re.search(r'(\d+)/(\d+)\s+PROBES FAILED', output)
    if m_fail:
        failed = int(m_fail.group(1))
        total = int(m_fail.group(2))
        return total - failed, failed, 0, total

    return 0, 1, 0, 1


def run_command(cmd: List[str], cwd: Path, env: Optional[Dict[str, str]] = None) -> tuple[int, str, float]:
    """Executes a command and returns (exit_code, combined_output, elapsed_ms)."""
    cmd_env = os.environ.copy()
    if env:
        cmd_env.update(env)

    start_time = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=cmd_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=180
        )
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        return proc.returncode, proc.stdout, elapsed_ms
    except subprocess.TimeoutExpired as e:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        output = (e.stdout or "") + "\n[ERROR: Test command timed out after 180s]"
        return 1, output, elapsed_ms
    except Exception as e:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        return 1, f"[ERROR: Execution exception: {e}]", elapsed_ms


def format_results_table(results: List[TestResult]) -> str:
    """Renders test results in a clean monospace ASCII table."""
    headers = ["Suite / Target", "Repo", "Type", "Status", "Passed / Total", "Time (ms)"]
    
    rows = []
    total_passed = 0
    total_failed = 0
    total_tests = 0
    total_time_ms = 0.0

    for r in results:
        status_str = "PASS" if r.passed else "FAIL"
        counts_str = f"{r.pass_count}/{r.total_count}" if r.total_count > 0 else ("PASS" if r.passed else "FAIL")
        time_str = f"{r.elapsed_ms:.1f} ms"
        
        rows.append([
            r.name,
            r.repo,
            r.test_type,
            status_str,
            counts_str,
            time_str
        ])
        
        total_passed += r.pass_count
        total_failed += r.fail_count
        total_tests += r.total_count
        total_time_ms += r.elapsed_ms

    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(val)))

    # Add padding
    col_widths = [w + 2 for w in col_widths]

    def build_separator(char="-", join_char="+"):
        return join_char + join_char.join(char * w for w in col_widths) + join_char

    def build_row(values, join_char="|"):
        cells = []
        for i, val in enumerate(values):
            cells.append(f" {val}".ljust(col_widths[i]))
        return join_char + join_char.join(cells) + join_char

    lines = []
    lines.append(build_separator("=", "+"))
    lines.append(build_row(headers))
    lines.append(build_separator("=", "+"))

    for row in rows:
        lines.append(build_row(row))

    lines.append(build_separator("-", "+"))

    # Summary Line
    all_passed = all(r.passed for r in results) if results else False
    overall_status = "ALL SUITES PASSED" if all_passed else "SOME SUITES FAILED"
    passed_suites = len([r for r in results if r.passed])
    summary_left = f" Status: {overall_status} | {passed_suites}/{len(results)} Suites OK | {total_passed}/{total_tests} Tests Passed"
    summary_right = f"Total Time: {total_time_ms:.1f} ms "
    
    total_width = sum(col_widths) + len(col_widths) - 1
    remaining_space = total_width - len(summary_left) - len(summary_right)
    if remaining_space > 0:
        summary_line = "|" + summary_left + (" " * remaining_space) + summary_right + "|"
    else:
        summary_line = f"| {summary_left} | {summary_right} |"

    lines.append(summary_line)
    lines.append(build_separator("=", "+"))

    return "\n".join(lines)


def repo_matches(repo_name: str, filter_repo: Optional[str]) -> bool:
    """Checks if a repo name matches the filter."""
    if not filter_repo:
        return True
    filter_norm = filter_repo.strip().lower().replace("_", "-")
    repo_norm = repo_name.strip().lower().replace("_", "-")
    return filter_norm in repo_norm or repo_norm in filter_norm


def run_unit_tests(filter_repo: Optional[str] = None) -> List[TestResult]:
    """Executes all deterministic offline unit test suites."""
    results = []

    # 1. common-lib Unit Tests
    if repo_matches("common-lib", filter_repo):
        cwd = ROOT_DIR / "common-lib"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="common-lib pytest (Unit)",
            repo="common-lib",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    # 2. discord-quant-bot Unit Tests
    if repo_matches("discord-quant-bot", filter_repo) and (ROOT_DIR / "discord-quant-bot").is_dir():
        cwd = ROOT_DIR / "discord-quant-bot"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="discord-quant-bot pytest (Unit)",
            repo="discord-quant-bot",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    # 3. gexdex-api Unit Tests
    if repo_matches("gexdex-api", filter_repo) and (ROOT_DIR / "gexdex-api").is_dir():
        cwd = ROOT_DIR / "gexdex-api"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="gexdex-api pytest (Unit)",
            repo="gexdex-api",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    # 4. ibkr-historical-data-pipeline Unit Tests
    if repo_matches("ibkr-historical-data-pipeline", filter_repo):
        cwd = ROOT_DIR / "ibkr-historical-data-pipeline"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="ibkr-pipeline pytest (Unit)",
            repo="ibkr-historical-data-pipeline",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    # 5. quant-level-pipeline Unit Tests
    if repo_matches("quant-level-pipeline", filter_repo):
        cwd = ROOT_DIR / "quant-level-pipeline"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="quant-level-pipeline pytest (Unit)",
            repo="quant-level-pipeline",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    # 6. quant-pwa Gateway Pytest Unit Tests
    if repo_matches("quant-pwa", filter_repo):
        cwd = ROOT_DIR / "quant-pwa"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "gateway/tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="quant-pwa Gateway pytest (Unit)",
            repo="quant-pwa",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

        # 7. quant-pwa Frontend Node DOM Tests
        node_tests = [
            ("Cockpit View DOM", "tests/test_cockpit_view.js"),
            ("Watchlist View DOM", "tests/test_watchlist_view.js"),
            ("SPX Levels View DOM", "tests/test_levels_view.js"),
            ("Settings Flow Modal DOM", "tests/test_settings_flow_modal.js"),
            ("Vertical Table UI DOM", "tests/test_vertical_table_ui.js"),
            ("Auth Guard & Lock Screen DOM", "tests/test_auth_guard.js"),
            ("Browser Layout & WCAG DOM", "tests/audit_layout.js")
        ]
        frontend_dir = ROOT_DIR / "quant-pwa" / "frontend"
        for test_title, test_file in node_tests:
            if (frontend_dir / test_file).exists():
                code, out, elapsed = run_command(["node", test_file], cwd=frontend_dir)
                passed, failed, skipped, total = parse_node_test_output(out)
                ok = (code == 0) and (failed == 0)
                results.append(TestResult(
                    name=f"quant-pwa {test_title}",
                    repo="quant-pwa",
                    test_type="Node-DOM",
                    passed=ok,
                    elapsed_ms=elapsed,
                    pass_count=passed,
                    fail_count=failed,
                    skip_count=skipped,
                    total_count=total,
                    output=out
                ))

    # 8. unusual-option-flow-pipeline Unit Tests
    if repo_matches("unusual-option-flow-pipeline", filter_repo):
        cwd = ROOT_DIR / "unusual-option-flow-pipeline"
        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "not integration", "tests"],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        ok = (code == 0) and (failed == 0)
        results.append(TestResult(
            name="unusual-flow-pipeline pytest (Unit)",
            repo="unusual-option-flow-pipeline",
            test_type="Unit",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    return results


def run_integration_tests(filter_repo: Optional[str] = None) -> List[TestResult]:
    """Executes live integration and scraper test suites."""
    results = []

    target_repos = [
        ("common-lib", ROOT_DIR / "common-lib", "tests"),
        ("quant-level-pipeline", ROOT_DIR / "quant-level-pipeline", "tests"),
        ("ibkr-historical-data-pipeline", ROOT_DIR / "ibkr-historical-data-pipeline", "tests"),
        ("unusual-option-flow-pipeline", ROOT_DIR / "unusual-option-flow-pipeline", "tests")
    ]

    for repo_name, cwd, test_dir in target_repos:
        if not repo_matches(repo_name, filter_repo) or not cwd.is_dir():
            continue

        code, out, elapsed = run_command(
            [PYTHON_EXE, "-m", "pytest", "-m", "integration", test_dir],
            cwd=cwd
        )
        passed, failed, skipped, total = parse_pytest_output(out)
        
        # If no tests collected or deselected
        if total == 0 and ("collected 0 items" in out or "no tests ran" in out):
            ok = True
            passed = 0
            total = 0
        else:
            ok = (code == 0) and (failed == 0)

        results.append(TestResult(
            name=f"{repo_name} pytest (Integration)",
            repo=repo_name,
            test_type="Integration",
            passed=ok,
            elapsed_ms=elapsed,
            pass_count=passed,
            fail_count=failed,
            skip_count=skipped,
            total_count=total,
            output=out
        ))

    return results


def run_smoke_tests(host: str = "192.168.1.68", port: int = 8096, filter_repo: Optional[str] = None) -> List[TestResult]:
    """Calls quant-pwa/scripts/smoke_test.py against specified target."""
    results = []
    if not repo_matches("quant-pwa", filter_repo):
        return results

    smoke_script = ROOT_DIR / "quant-pwa" / "scripts" / "smoke_test.py"
    if not smoke_script.exists():
        results.append(TestResult(
            name="quant-pwa Smoke Test Probe",
            repo="quant-pwa",
            test_type="Smoke",
            passed=False,
            elapsed_ms=0.0,
            output=f"Smoke script not found at {smoke_script}"
        ))
        return results

    cwd = ROOT_DIR / "quant-pwa"
    code, out, elapsed = run_command(
        [PYTHON_EXE, str(smoke_script), "--host", host, "--port", str(port)],
        cwd=cwd
    )
    passed, failed, skipped, total = parse_smoke_output(out)
    ok = (code == 0) and (failed == 0)
    
    results.append(TestResult(
        name=f"quant-pwa Gateway Smoke Probe ({host}:{port})",
        repo="quant-pwa",
        test_type="Smoke",
        passed=ok,
        elapsed_ms=elapsed,
        pass_count=passed,
        fail_count=failed,
        skip_count=skipped,
        total_count=total,
        output=out
    ))
    return results


def main():
    parser = argparse.ArgumentParser(
        description="Master Test Runner & Verification Harness across Quant System Repositories"
    )
    parser.add_argument("--unit", action="store_true", help="Runs deterministic unit test suites across all repos (pytest -m 'not integration', Node DOM tests)")
    parser.add_argument("--integration", action="store_true", help="Runs live integration/scraper tests across repos")
    parser.add_argument("--smoke", action="store_true", help="Calls quant-pwa/scripts/smoke_test.py against specified host/port")
    parser.add_argument("--all", action="store_true", help="Executes the full test suite (Unit + Integration + Smoke)")
    parser.add_argument("--repo", type=str, default=None, help="Filters test execution to a specific repository (e.g. quant-pwa, common-lib)")
    parser.add_argument("--host", type=str, default="192.168.1.68", help="Target host for smoke test (default: 192.168.1.68)")
    parser.add_argument("--port", type=int, default=8096, help="Target port for smoke test (default: 8096)")
    parser.add_argument("--verbose", "-v", action="store_true", help="Display full stdout/stderr from test runners")

    args = parser.parse_args()

    # If no test suite specified, default to --unit
    if not (args.unit or args.integration or args.smoke or args.all):
        args.unit = True

    print("\n" + "=" * 80)
    print(" [QUANT SYSTEM] MASTER AGENT TEST RUNNER & VERIFICATION HARNESS")
    print("=" * 80)

    selected_modes = []
    if args.all or args.unit:
        selected_modes.append("UNIT")
    if args.all or args.integration:
        selected_modes.append("INTEGRATION")
    if args.all or args.smoke:
        selected_modes.append(f"SMOKE ({args.host}:{args.port})")

    print(f" Modes Enabled: {', '.join(selected_modes)}")
    if args.repo:
        print(f" Repo Filter:   {args.repo}")
    print("=" * 80 + "\n")

    results: List[TestResult] = []

    if args.all or args.unit:
        print("[*] Executing Deterministic Unit Tests...")
        results.extend(run_unit_tests(filter_repo=args.repo))

    if args.all or args.integration:
        print("[*] Executing Live Integration Tests...")
        results.extend(run_integration_tests(filter_repo=args.repo))

    if args.all or args.smoke:
        print("[*] Executing Smoke Probes...")
        results.extend(run_smoke_tests(host=args.host, port=args.port, filter_repo=args.repo))

    print("\n" + format_results_table(results) + "\n")

    # If verbose or if any test failed, print failure outputs
    failed_results = [r for r in results if not r.passed]
    if failed_results:
        print("\n" + "!" * 80)
        print(f" [WARNING] FAILED TEST SUITE DETAILS ({len(failed_results)} Suite(s) Failed):")
        print("!" * 80 + "\n")
        for fr in failed_results:
            print(f"--- [FAILED] {fr.name} (Repo: {fr.repo}) ---")
            print(fr.output.strip())
            print("-" * 80 + "\n")

    if args.verbose and not failed_results:
        print("\n" + "=" * 80)
        print(" [INFO] VERBOSE SUITE LOGS:")
        print("=" * 80 + "\n")
        for r in results:
            print(f"--- {r.name} ---")
            print(r.output.strip())
            print("-" * 80 + "\n")

    if any(not r.passed for r in results):
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    main()
