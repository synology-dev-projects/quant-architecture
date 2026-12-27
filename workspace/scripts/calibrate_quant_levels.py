#!/usr/bin/env python3
"""
scripts/calibrate_quant_levels.py

Walk-forward calibration & benchmark CLI for FEAT-004 (Proprietary SPX Quant Levels Model).
Evaluates:
  - Brier Score & Brier Skill Score (4-factor model vs Raw IV N(d2))
  - Expected Calibration Error (ECE)
  - TE Fidelity (MAE in SPX pts, +-5 / +-10 pt match rates)
  - Empirical Hold-to-Close Rate on touched BUY/SELL zones (both TE and Model)

Usage:
  python scripts/calibrate_quant_levels.py --demo
  python scripts/calibrate_quant_levels.py --api-base http://192.168.1.68:8095 --days 60
  python scripts/calibrate_quant_levels.py --days 30   (direct TimescaleDB mode)
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
COMMON_LIB_PATHS = [
    ROOT / ".worktrees" / "common-lib" / "FEAT-004",
    ROOT / "common-lib",
]
for p in COMMON_LIB_PATHS:
    if (p / "common_lib" / "calculators" / "quant_levels_model.py").exists():
        sys.path.insert(0, str(p))
        break

from common_lib.calculators.quant_levels_model import (
    calibrated_prob_close_above,
    generate_spx_quant_levels,
)
from common_lib.calculators.quant_levels_calibrator import (
    ProbabilityObservation,
    evaluate_probability_observations,
    evaluate_te_fidelity,
)


def _http_get_json(url: str, timeout: float = 10.0) -> Any:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_api_benchmark(api_base: str, days: int = 60) -> Dict[str, Any]:
    """Run real walk-forward backtest using historical SPX TE levels & candles from Quant PWA API."""
    base = api_base.rstrip("/")
    dates: List[str] = _http_get_json(f"{base}/api/quant-levels/dates?ticker=SPX")
    target_dates = [d for d in dates if d][:days]

    te_obs: List[ProbabilityObservation] = []
    model_obs: List[ProbabilityObservation] = []
    fidelities: List[Dict[str, Any]] = []
    evaluated_days = 0
    skipped_days = 0
    prev_summary: Dict[str, float] = {}

    # Walk chronologically oldest -> newest so prior-day H/L has zero lookahead
    for dt in reversed(target_dates):
        try:
            lvl_resp = _http_get_json(f"{base}/api/quant-levels/data?ticker=SPX&as_of_date={dt}")
            candle_resp = _http_get_json(f"{base}/api/quant-levels/candles?ticker=SPX&as_of_date={dt}")
        except Exception:
            skipped_days += 1
            continue

        s_open = candle_resp.get("session_open")
        s_close = candle_resp.get("session_close")
        s_high = candle_resp.get("session_high")
        s_low = candle_resp.get("session_low")
        te_levels = lvl_resp.get("levels") or []
        if not (s_open and s_close and s_high and s_low and te_levels):
            skipped_days += 1
            continue

        vix_val = ((lvl_resp.get("macro_context") or {}).get("vix") or {}).get("price")
        iv_annual = (float(vix_val) / 100.0) if (vix_val and float(vix_val) > 0) else 0.16

        gamma_ctx = ((lvl_resp.get("conviction_context") or {}).get("gamma") or {})
        strikes: List[Dict[str, Any]] = []
        if gamma_ctx.get("call_wall"):
            strikes.append({"strike": float(gamma_ctx["call_wall"]), "call_gex": 1000.0, "put_gex": 0.0, "net_gex": 1000.0, "call_oi": 10000, "put_oi": 0})
        if gamma_ctx.get("put_wall"):
            strikes.append({"strike": float(gamma_ctx["put_wall"]), "call_gex": 0.0, "put_gex": -1000.0, "net_gex": -1000.0, "call_oi": 0, "put_oi": 10000})
        if gamma_ctx.get("zero_gex_level"):
            strikes.append({"strike": float(gamma_ctx["zero_gex_level"]), "call_gex": 100.0, "put_gex": -100.0, "net_gex": 0.0, "call_oi": 1000, "put_oi": 1000})

        net_gex = float(gamma_ctx.get("net_gex") or 0.0)
        net_gex_z = 0.8 if net_gex > 0 else (-0.8 if net_gex < 0 else 0.0)

        # Evaluate TE levels with our IV-anchored close probability model (at session open -> close)
        te_prices: List[float] = []
        for lv in te_levels:
            p = float(lv["start_price"])
            if lv.get("end_price") is not None:
                p = (p + float(lv["end_price"])) / 2.0
            te_prices.append(p)
            cal_p, raw_p = calibrated_prob_close_above(
                spot=float(s_open),
                level=p,
                iv_annual=iv_annual,
                remaining_minutes=390.0,
                net_gex_z=net_gex_z,
            )
            te_obs.append(ProbabilityObservation(
                level_price=p,
                level_type=str(lv.get("type") or "PIVOT").upper(),
                model_prob_above=cal_p,
                raw_iv_prob_above=raw_p,
                actual_close=float(s_close),
                session_high=float(s_high),
                session_low=float(s_low),
            ))

        # Generate proprietary levels using strictly prior-day H/L + current open/IV/walls
        model_out = generate_spx_quant_levels(
            spot_price=float(s_open),
            strike_rows=strikes,
            vix=float(vix_val) if vix_val else None,
            ohlcv_summary=prev_summary if prev_summary else None,
            remaining_minutes=390.0,
        )
        m_prices = [lv.midpoint for lv in model_out["levels"]]
        fidelities.append(evaluate_te_fidelity(m_prices, te_prices))
        for lv in model_out["levels"]:
            model_obs.append(ProbabilityObservation(
                level_price=lv.midpoint,
                level_type=lv.type,
                model_prob_above=lv.prob_close_above,
                raw_iv_prob_above=lv.raw_iv_prob_above,
                actual_close=float(s_close),
                session_high=float(s_high),
                session_low=float(s_low),
            ))

        prev_summary = {"prior_high": float(s_high), "prior_low": float(s_low), "vwap": (float(s_high) + float(s_low) + float(s_close)) / 3.0}
        evaluated_days += 1

    maes = [f["mae_pts"] for f in fidelities if f["mae_pts"] is not None]
    m5s = [f["match_5pt_pct"] for f in fidelities]
    m10s = [f["match_10pt_pct"] for f in fidelities]
    return {
        "mode": "api_historical_backtest",
        "api_base": base,
        "requested_days": days,
        "evaluated_days": evaluated_days,
        "skipped_days": skipped_days,
        "date_range": f"{target_dates[-1]} -> {target_dates[0]}" if target_dates else None,
        "te_levels_evaluated_with_iv_model": evaluate_probability_observations(te_obs),
        "proprietary_levels_evaluated": evaluate_probability_observations(model_obs),
        "te_fidelity": {
            "avg_mae_pts": round(sum(maes) / len(maes), 2) if maes else None,
            "avg_match_5pt_pct": round(sum(m5s) / len(m5s), 1) if m5s else None,
            "avg_match_10pt_pct": round(sum(m10s) / len(m10s), 1) if m10s else None,
        },
        "caveat": "Prod API returns current/latest gamma walls & VIX snapshot rather than per-day historical snapshots; run directly against TimescaleDB gexdex_snapshots for full historical GEX fidelity.",
        "targets": {
            "brier_target": "< 0.16 and BSS >= +0.05 vs raw IV",
            "ece_target": "<= 0.05",
            "te_mae_target": "<= 12.0 SPX pts",
            "hold_rate_target": ">= 60%",
        },
    }


def run_demo_benchmark() -> Dict[str, Any]:
    """Deterministic synthetic multi-session benchmark (zero DB required)."""
    sessions = [
        {"spot": 6000.0, "vix": 15.0, "close": 6022.0, "high": 6048.0, "low": 5985.0, "te": [5950.0, 6000.0, 6050.0], "net_gex_sign": 1.0},
        {"spot": 6025.0, "vix": 16.5, "close": 5995.0, "high": 6045.0, "low": 5978.0, "te": [5975.0, 6025.0, 6075.0], "net_gex_sign": 1.0},
        {"spot": 5990.0, "vix": 22.0, "close": 5920.0, "high": 6010.0, "low": 5912.0, "te": [5940.0, 5990.0, 6040.0], "net_gex_sign": -1.0},
    ]
    obs: List[ProbabilityObservation] = []
    fidelity_runs: List[Dict[str, Any]] = []

    for s in sessions:
        spot = s["spot"]
        sign = s["net_gex_sign"]
        strikes = [
            {"strike": spot - 50, "call_gex": 100, "put_gex": -800 * sign, "net_gex": -700 * sign, "call_oi": 1000, "put_oi": 15000},
            {"strike": spot, "call_gex": 300, "put_gex": -300, "net_gex": 0, "call_oi": 5000, "put_oi": 5000},
            {"strike": spot + 50, "call_gex": 1200 * sign, "put_gex": -100, "net_gex": 1100 * sign, "call_oi": 19000, "put_oi": 1000},
        ]
        res = generate_spx_quant_levels(spot_price=spot, strike_rows=strikes, vix=s["vix"])
        model_prices = [lv.midpoint for lv in res["levels"]]
        fidelity_runs.append(evaluate_te_fidelity(model_prices, s["te"]))
        for lv in res["levels"]:
            obs.append(ProbabilityObservation(
                level_price=lv.midpoint,
                level_type=lv.type,
                model_prob_above=lv.prob_close_above,
                raw_iv_prob_above=lv.raw_iv_prob_above,
                actual_close=s["close"],
                session_high=s["high"],
                session_low=s["low"],
            ))

    prob_report = evaluate_probability_observations(obs)
    maes = [f["mae_pts"] for f in fidelity_runs if f["mae_pts"] is not None]
    return {
        "mode": "demo",
        "sessions_evaluated": len(sessions),
        "probability_metrics": prob_report,
        "te_fidelity_avg_mae_pts": round(sum(maes) / len(maes), 2) if maes else None,
        "targets": {
            "brier_target": "< 0.16 and BSS >= +0.05 vs raw IV",
            "ece_target": "<= 0.05",
            "te_mae_target": "<= 12.0 SPX pts",
            "hold_rate_target": ">= 60%",
        },
    }


def main():
    parser = argparse.ArgumentParser(description="FEAT-004 SPX Quant Levels Calibration & Benchmark CLI")
    parser.add_argument("--demo", action="store_true", help="Run offline synthetic benchmark without DB")
    parser.add_argument("--api-base", default=None, help="Run real historical backtest via Quant PWA API (e.g. http://192.168.1.68:8095)")
    parser.add_argument("--days", type=int, default=60, help="Historical trading days to evaluate")
    args = parser.parse_args()

    if args.demo:
        print(json.dumps(run_demo_benchmark(), indent=2))
        return

    if args.api_base:
        print(json.dumps(run_api_benchmark(args.api_base, days=args.days), indent=2))
        return

    try:
        from common_lib.config.main_config import load_config
        from common_lib.connectors import postgres
        cfg = load_config()
        df = postgres.sql(cfg, "SELECT COUNT(DISTINCT DATE(datetime)) AS days FROM quant_lvl_data_te WHERE ticker = 'SPX';")
        days_avail = int(df.iloc[0]["days"]) if not df.empty else 0
        print(json.dumps({
            "mode": "timescaledb",
            "requested_days": args.days,
            "available_spx_te_days": days_avail,
            "note": "Use --api-base http://192.168.1.68:8095 to run the full historical backtest from this host.",
        }, indent=2))
    except Exception as exc:
        print(json.dumps({"status": "error", "message": f"DB unavailable ({exc}). Use --api-base or --demo."}), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
