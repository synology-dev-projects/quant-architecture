#!/usr/bin/env python3
"""
Quant System Daily Cycle Orchestrator & Dependency Manager.

Executes all quant pipelines in topological order with automated checkpoint
resumption, in-flight exponential backoff retries, and failure isolation.

Usage:
    python scripts/run_daily_cycle.py [--date YYYY-MM-DD] [--from PIPELINE] [--only PIPELINE] [--force-all] [--dry-run]
"""

import os
import sys

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import argparse
import logging
from datetime import datetime, date, timezone
from typing import Optional

# Setup candidate import paths
script_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(script_dir)

for path in [
    root_dir,
    os.path.join(root_dir, "common-lib"),
    os.path.join(root_dir, "quant-pwa", "gateway"),
    os.path.join(root_dir, "gexdex-snapshot-pipeline"),
    os.path.join(root_dir, "market-confluence-pipeline"),
    os.path.join(root_dir, "unusual-option-flow-pipeline"),
    os.path.join(root_dir, "quant-level-pipeline"),
]:
    if os.path.exists(path) and path not in sys.path:
        sys.path.insert(0, path)

from common_lib.config.main_config import load_config
from common_lib.connectors.postgres import get_postgres_engine
from common_lib.orchestration import (
    PIPELINE_DAG,
    get_topological_order,
    run_dag_cycle,
    ensure_pipeline_runs_table,
)


def get_default_session_date() -> date:
    """
    Computes the expected last market trade session date.
    The daily cycle executes at Market Open (09:15 ET) based on the last
    completed market session (delegating to get_last_market_day).
    """
    try:
        from app.routers.flow_status import get_last_market_day
        import zoneinfo

        et_tz = zoneinfo.ZoneInfo("America/New_York")
        now_et = datetime.now(et_tz)
        return get_last_market_day(now_et)
    except Exception:
        pass

    try:
        import pandas as pd
        from pandas.tseries.holiday import USFederalHolidayCalendar
        import zoneinfo
        from datetime import time, timedelta

        et_tz = zoneinfo.ZoneInfo("America/New_York")
        now_et = datetime.now(et_tz)

        weekday = now_et.weekday()
        cutoff_time = time(6, 30)
        is_after_cutoff = now_et.time() >= cutoff_time

        holidays = set()
        try:
            cal = USFederalHolidayCalendar()
            start_search = (now_et - timedelta(days=30)).date()
            end_search = (now_et + timedelta(days=5)).date()
            holidays = set(d.date() for d in cal.holidays(start=start_search, end=end_search))
        except Exception:
            pass

        if weekday == 5:  # Saturday
            candidate = (now_et - timedelta(days=1)).date()
        elif weekday == 6:  # Sunday
            candidate = (now_et - timedelta(days=2)).date()
        elif weekday == 0:  # Monday
            candidate = (now_et - timedelta(days=3)).date()
        elif weekday == 1:  # Tuesday
            candidate = (now_et - timedelta(days=1)).date() if is_after_cutoff else (now_et - timedelta(days=4)).date()
        else:
            candidate = (now_et - timedelta(days=1)).date() if is_after_cutoff else (now_et - timedelta(days=2)).date()

        while candidate.weekday() >= 5 or candidate in holidays:
            candidate -= timedelta(days=1)

        return candidate
    except Exception:
        return datetime.now(timezone.utc).date()


def print_banner(session_date: date, dry_run: bool = False) -> None:
    mode_str = "[DRY-RUN SIMULATION]" if dry_run else "[PRODUCTION RUN]"
    print("=" * 80)
    print(f"   QUANT SYSTEM DAILY ORCHESTRATOR & DEPENDENCY ENGINE {mode_str}")
    print(f"   Target Market Session: {session_date}")
    print("=" * 80)


def print_summary_table(results: dict) -> None:
    print("\n" + "-" * 80)
    print(f" {'PIPELINE':<24} | {'STATUS':<24} | {'ROWS':<8} | {'DURATION':<8} | {'INFO'}")
    print("-" * 80)

    for p_name, r in results.items():
        status = r.get("status", "UNKNOWN")
        rows = str(r.get("rows_affected", "-"))
        dur = f"{r.get('duration_sec', 0.0)}s" if "duration_sec" in r else "-"
        info = r.get("reason") or r.get("error") or ""
        if len(info) > 28:
            info = info[:25] + "..."

        # Color/icon prefix
        icon = "✅" if "SUCCESS" in status else ("🚫" if "SKIPPED" in status else "❌")
        print(f" {icon} {p_name:<21} | {status:<24} | {rows:<8} | {dur:<8} | {info}")

    print("-" * 80 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Quant System Daily Cycle Orchestrator & Dependency Manager")
    parser.add_argument("--date", type=str, help="Market session date (YYYY-MM-DD). Defaults to latest completed trade session.")
    parser.add_argument("--from", dest="from_pipeline", type=str, help="Resume execution starting from this pipeline and cascade downstream.")
    parser.add_argument("--only", dest="only_pipeline", type=str, help="Execute only this single pipeline.")
    parser.add_argument("--force-all", action="store_true", help="Force re-run even if pipeline previously succeeded.")
    parser.add_argument("--dry-run", action="store_true", help="Display execution plan without executing jobs.")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose debug logging.")

    args = parser.parse_args()

    # Configure logging
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )

    # 1. Resolve Target Date
    if args.date:
        try:
            session_date = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            print(f"❌ Error: Invalid date format '{args.date}'. Expected YYYY-MM-DD.")
            sys.exit(1)
    else:
        session_date = get_default_session_date()

    print_banner(session_date, dry_run=args.dry_run)

    # 2. Initialize Database Engine
    config = load_config()
    try:
        engine = get_postgres_engine(config)
        ensure_pipeline_runs_table(engine)
    except Exception as e:
        print(f"❌ Error: Could not initialize database connection: {e}")
        sys.exit(1)

    # 3. Dry-Run Mode
    if args.dry_run:
        plan_res = run_dag_cycle(
            engine=engine,
            session_date=session_date,
            from_pipeline=args.from_pipeline,
            only_pipeline=args.only_pipeline,
            force_all=args.force_all,
            dry_run=True,
        )

        print("\n📋 EXECUTION PLAN:")
        for step in plan_res["plan"]:
            print(f"  • {step['pipeline_name']:<22} -> Action: {step['planned_action']}")
            if step['upstreams']:
                print(f"    Dependencies: {', '.join(step['upstreams'])}")
        print("\nDry-run simulation completed. Zero modifications executed.\n")
        sys.exit(0)

    # 4. Real Execution Mode
    cycle_res = run_dag_cycle(
        engine=engine,
        session_date=session_date,
        from_pipeline=args.from_pipeline,
        only_pipeline=args.only_pipeline,
        force_all=args.force_all,
        dry_run=False,
    )

    print_summary_table(cycle_res["results"])

    # Check for any fatal failures
    has_failures = any(r.get("status") == "FAILED" for r in cycle_res["results"].values())
    if has_failures:
        print(f"🚨 Daily cycle completed with failures in {cycle_res['cycle_duration_sec']}s. Check alerts.")
        sys.exit(1)
    else:
        print(f"🎉 Daily cycle completed successfully in {cycle_res['cycle_duration_sec']}s.")
        sys.exit(0)


if __name__ == "__main__":
    main()
