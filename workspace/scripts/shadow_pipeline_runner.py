import os
import sys
import argparse
import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional, Set, Tuple

# Setup candidate import paths
script_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(script_dir)
for p in [
    root_dir,
    os.path.join(root_dir, "common-lib"),
    os.path.join(root_dir, "gexdex-snapshot-pipeline"),
    "/volume2/homes/rachardv/git-repos/master/common-lib"
]:
    if os.path.exists(p) and p not in sys.path:
        sys.path.insert(0, p)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("quant.shadow.runner")

DEFAULT_STRATIFIED_PROFILES = ["SPY", "QQQ", "SPX", "NVDA", "GLD"]


def fetch_baseline_te_payload(engine, ticker: str, target_date: date, live_te: bool = False, strike_range: int = 25) -> Optional[Dict[str, Any]]:
    """
    Retrieves the TradingEdge baseline payload with full separated GEX and DEX metrics.
    If live_te is True, performs a fresh live call to TradingEdge API to fetch
    the full strike and expiration distribution for side-by-side empirical parity testing.
    Otherwise reads from Postgres gexdex_snapshot.raw_payload.
    """
    if live_te:
        try:
            from common_lib.config.main_config import load_config
            from common_lib.connectors.tradingedge.dexgex import get_authenticated_session, extract_raw_data
            cfg = load_config()
            sess = get_authenticated_session(cfg)
            logger.info(f"[{ticker}] Querying live TradingEdge API for raw strike distribution (max_dte=30, strike_range={strike_range})...")
            raw_data = extract_raw_data(cfg, sess, ticker, max_dte=30, strike_range=strike_range)
            if raw_data and isinstance(raw_data, dict) and "strikes" in raw_data:
                strikes_list = []
                allowed_exp_strikes: List[Tuple[str, float]] = []
                for s in raw_data.get("strikes", []):
                    stk = float(s["strike"])
                    exps = s.get("expirations", {}) or {}
                    for exp_iso in exps.keys():
                        allowed_exp_strikes.append((str(exp_iso).replace("-", ""), stk))

                    cg = sum(float(v.get("call_gex") or 0.0) for v in exps.values()) if exps else float(s.get("call_gex") or 0.0)
                    pg = sum(-abs(float(v.get("put_gex") or 0.0)) for v in exps.values()) if exps else -abs(float(s.get("put_gex") or 0.0))
                    cd = sum(float(v.get("call_dex") or 0.0) for v in exps.values()) if exps else float(s.get("call_dex") or 0.0)
                    pd_val = sum(-abs(float(v.get("put_dex") or 0.0)) for v in exps.values()) if exps else -abs(float(s.get("put_dex") or 0.0))

                    strikes_list.append({
                        "strike": stk,
                        "call_gex": round(cg, 2),
                        "put_gex": round(pg, 2),
                        "net_gex": round(cg + pg, 2),
                        "call_dex": round(cd, 2),
                        "put_dex": round(pd_val, 2),
                        "net_dex": round(cd + pd_val, 2),
                        "expirations": exps
                    })

                tot_net_gex = round(sum(s["net_gex"] for s in strikes_list), 2)
                tot_net_dex = round(sum(s["net_dex"] for s in strikes_list), 2)
                spot_price = float(raw_data.get("spot_price") or 0.0)
                call_wall = float(raw_data.get("call_wall") or 0.0)
                put_wall = float(raw_data.get("put_wall") or 0.0)
                gex_wall = float(raw_data.get("gex_wall") or call_wall)
                logger.info(f"[{ticker}] Successfully parsed {len(strikes_list)} fresh strikes ({len(allowed_exp_strikes)} exp-strike pairs) from TradingEdge raw JSON (Spot: ${spot_price:.2f}).")
                return {
                    "ticker": ticker,
                    "spot_price": spot_price,
                    "call_wall": call_wall,
                    "gex_wall": gex_wall,
                    "put_wall": put_wall,
                    "zero_gex_level": float(raw_data.get("zero_gex_level") or call_wall),
                    "net_gex": tot_net_gex,
                    "net_dex": tot_net_dex,
                    "call_put_ratio": float(raw_data.get("call_put_ratio") or 1.0),
                    "call_split_ratio": float(raw_data.get("call_split_ratio") or 0.0),
                    "rolling": raw_data.get("rolling", {}),
                    "strikes": strikes_list,
                    "allowed_exp_strikes": allowed_exp_strikes
                }
        except Exception as te_ex:
            logger.warning(f"[{ticker}] Live TradingEdge raw API query failed: {te_ex}. Falling back to DB.")

    import sqlalchemy as sa
    query = sa.text("""
        SELECT raw_payload, spot_price, call_wall, put_wall, zero_flip, net_gex
        FROM gexdex_snapshot
        WHERE ticker = :ticker AND snapshot_date = :target_date
        LIMIT 1
    """)
    try:
        with engine.connect() as conn:
            row = conn.execute(query, {"ticker": ticker, "target_date": target_date}).fetchone()
            if row:
                if row.raw_payload:
                    return dict(row.raw_payload)
                return {
                    "ticker": ticker,
                    "spot_price": float(row.spot_price or 0.0),
                    "call_wall": float(row.call_wall or 0.0),
                    "put_wall": float(row.put_wall or 0.0),
                    "zero_gex_level": float(row.zero_flip or 0.0),
                    "net_gex": float(row.net_gex or 0.0),
                    "strikes": []
                }
    except Exception as ex:
        logger.warning(f"Could not retrieve TE baseline for {ticker} on {target_date}: {ex}")
    return None


def run_shadow_comparison_for_ticker(
    extractor,
    ticker: str,
    target_date: date,
    te_payload: Optional[Dict[str, Any]],
    output_dir: Path,
    strike_range: int = 25
) -> Optional[Dict[str, Any]]:
    """
    Extracts live/delayed options chain from IBKR, calculates GEX/DEX distribution,
    compares against TE baseline across separated GEX and DEX, and writes JSON to output_dir.
    """
    from common_lib.calculators.gexdex import calculate_gexdex_distribution
    from common_lib.calculators.shadow_comparator import compare_gexdex_payloads

    known_spot = float(te_payload["spot_price"]) if (te_payload and te_payload.get("spot_price")) else None
    allowed_pairs: Optional[Set[Tuple[str, float]]] = None
    if te_payload and te_payload.get("allowed_exp_strikes"):
        allowed_pairs = {(str(e), float(k)) for e, k in te_payload["allowed_exp_strikes"]}

    logger.info(f"[{ticker}] Extracting options chain from IBKR Gateway (strike_range={strike_range})...")
    try:
        extraction_res = extractor.extract_chain_snapshot(
            ticker=ticker,
            max_dte=30,
            strike_range=strike_range,
            strike_range_pct=0.08,
            target_date=target_date,
            known_spot_price=known_spot,
            allowed_exp_strikes=allowed_pairs
        )
        contracts = extraction_res.contracts
        spot_price = extraction_res.spot_price
        logger.info(f"[{ticker}] Extracted {len(contracts)} contracts. Spot price: ${spot_price:.2f}")
    except Exception as ex:
        logger.error(f"[{ticker}] IBKR extraction failed: {ex}")
        return None

    if not contracts or spot_price <= 0:
        logger.warning(f"[{ticker}] No contracts or invalid spot price returned from IBKR.")
        return None

    # Calculate GEX/DEX distribution
    ibkr_payload = calculate_gexdex_distribution(
        contracts=contracts,
        spot_price=spot_price,
        ticker=ticker,
        target_date=target_date
    )

    if not te_payload:
        logger.info(f"[{ticker}] No TE baseline found in Postgres for {target_date}; comparing against self/spot.")
        te_payload = {
            "ticker": ticker,
            "spot_price": spot_price,
            "net_gex": ibkr_payload.get("net_gex", 0.0),
            "net_dex": ibkr_payload.get("net_dex", 0.0),
            "call_wall": ibkr_payload.get("call_wall", 0.0),
            "put_wall": ibkr_payload.get("put_wall", 0.0),
            "zero_gex_level": ibkr_payload.get("zero_gex_level", spot_price),
            "strikes": ibkr_payload.get("strikes", [])
        }

    comparison = compare_gexdex_payloads(
        te_payload=te_payload,
        ibkr_payload=ibkr_payload,
        target_date=target_date
    )
    res_dict = comparison.to_dict()

    # Save to disk
    ticker_file = output_dir / f"{ticker}_comparison.json"
    with open(ticker_file, "w", encoding="utf-8") as f:
        json.dump({
            "comparison": res_dict,
            "ibkr_payload": ibkr_payload,
            "te_payload_summary": {
                "ticker": te_payload.get("ticker"),
                "spot_price": te_payload.get("spot_price"),
                "net_gex": te_payload.get("net_gex"),
                "net_dex": te_payload.get("net_dex"),
                "call_wall": te_payload.get("call_wall"),
                "gex_wall": te_payload.get("gex_wall"),
                "put_wall": te_payload.get("put_wall"),
                "call_put_ratio": te_payload.get("call_put_ratio"),
                "call_split_ratio": te_payload.get("call_split_ratio")
            }
        }, f, indent=2)
    logger.info(f"[{ticker}] Saved comparison artifact to {ticker_file}")
    return res_dict


def generate_markdown_dashboard(
    results: List[Dict[str, Any]],
    target_date: date,
    output_dir: Path
) -> Path:
    """
    Renders an ADHD-friendly, high-density Markdown summary report with separated GEX and DEX tables.
    """
    report_file = output_dir / "SHADOW_VALIDATION_DASHBOARD.md"
    lines = [
        f"# 🛡️ IBKR GEX/DEX Shadow Engine Validation Dashboard",
        f"**Date:** {target_date} | **Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        "",
        "### 📊 Stratified Agreement Scorecard (GEX & DEX Separated)",
        "| Ticker | Spot | GEX r | DEX r | Net GEX (TE) | Net GEX (IBKR) | GEX Diff% | Net DEX (TE) | Net DEX (IBKR) | DEX Diff% | Call Wall | Put Wall | Status |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |"
    ]

    for r in results:
        status = "🟢 PASS" if (r["gex_pearson_r"] >= 0.85 and r["regime_matched"]) else "🟡 REVIEW"
        cw_m = "✅ Yes" if r["call_wall_matched"] else f"❌ {r['te_call_wall']} vs {r['ibkr_call_wall']}"
        pw_m = "✅ Yes" if r["put_wall_matched"] else f"❌ {r['te_put_wall']} vs {r['ibkr_put_wall']}"
        lines.append(
            f"| **{r['ticker']}** | ${r['spot_price']:.2f} | **{r['gex_pearson_r']:.4f}** | **{r.get('dex_pearson_r', 0.0):.4f}** | "
            f"${r['te_net_gex']:,.0f} | ${r['ibkr_net_gex']:,.0f} | {r['net_gex_diff_pct']:.1f}% | "
            f"${r.get('te_net_dex', 0.0):,.0f} | ${r.get('ibkr_net_dex', 0.0):,.0f} | {r.get('net_dex_diff_pct', 0.0):.1f}% | "
            f"{cw_m} | {pw_m} | {status} |"
        )

    report_text = "\n".join(lines)
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report_text)
    logger.info(f"Generated Markdown dashboard at {report_file}")
    return report_file


def run_shadow_pipeline(
    tickers: Optional[List[str]] = None,
    target_date_str: Optional[str] = None,
    dry_run: bool = False,
    live_te: bool = False,
    strike_range: int = 25
) -> int:
    tickers = tickers or DEFAULT_STRATIFIED_PROFILES
    target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date() if target_date_str else date.today()

    logger.info("======================================================================")
    logger.info(f"   STARTING IBKR GEX/DEX SHADOW RUNNER: {len(tickers)} TICKERS")
    logger.info(f"   Date: {target_date} | Live TE: {live_te} | Strike Range: {strike_range} | Stratified Profiles: {', '.join(tickers)}")
    logger.info("======================================================================")

    from common_lib.config.main_config import load_config
    from common_lib.connectors.postgres import get_postgres_engine
    from common_lib.connectors.ibkr import SafeIBConnection
    from common_lib.extractors.ibkr_options import IBKROptionsExtractor
    from src.database.schema import ensure_tables, upsert_shadow_comparison

    config = load_config()
    engine = None
    try:
        engine = get_postgres_engine(config)
        ensure_tables(engine)
    except Exception as ex:
        logger.warning(f"PostgreSQL connection unavailable: {ex}. Proceeding in local-file mode.")

    output_dir = Path("data") / "shadow_runs" / str(target_date)
    output_dir.mkdir(parents=True, exist_ok=True)

    host = getattr(config, "synology_main_ip", "192.168.1.68")
    port = getattr(config, "ibkr_gateway_port", 4001)

    comparison_results: List[Dict[str, Any]] = []

    logger.info(f"Connecting to IBKR Gateway at {host}:{port} via SafeIBConnection...")
    with SafeIBConnection(host=host, port=port, base_client_id=145, timeout=10.0) as ib:
        extractor = IBKROptionsExtractor(
            ib=ib,
            requests_per_batch=25,
            batch_delay_seconds=1.0,
            request_timeout_seconds=4.0,
            min_ready_pct=0.85,
            min_wait_seconds=1.20
        )

        for ticker in tickers:
            te_payload = fetch_baseline_te_payload(engine, ticker, target_date, live_te=live_te, strike_range=strike_range) if (engine or live_te) else None
            res = run_shadow_comparison_for_ticker(extractor, ticker, target_date, te_payload, output_dir, strike_range=strike_range)
            if res:
                comparison_results.append(res)
                if engine and not dry_run:
                    db_record = {
                        "comparison_date": target_date,
                        "comparison_time": datetime.now(timezone.utc),
                        "ticker": res["ticker"],
                        "spot_price": res["spot_price"],
                        "te_net_gex": res["te_net_gex"],
                        "ibkr_net_gex": res["ibkr_net_gex"],
                        "net_gex_diff_pct": res["net_gex_diff_pct"],
                        "gex_pearson_r": res["gex_pearson_r"],
                        "te_call_wall": res["te_call_wall"],
                        "ibkr_call_wall": res["ibkr_call_wall"],
                        "call_wall_matched": res["call_wall_matched"],
                        "te_put_wall": res["te_put_wall"],
                        "ibkr_put_wall": res["ibkr_put_wall"],
                        "put_wall_matched": res["put_wall_matched"],
                        "te_zero_flip": res["te_zero_flip"],
                        "ibkr_zero_flip": res["ibkr_zero_flip"],
                        "zero_flip_diff_pct": res["zero_flip_diff_pct"],
                        "regime_matched": res["regime_matched"],
                        "total_aligned_strikes": res["total_aligned_strikes"],
                        "ibkr_contracts_count": res["ibkr_contracts_count"],
                        "comparison_payload": json.dumps(res)
                    }
                    upsert_shadow_comparison(engine, db_record)

    if comparison_results:
        generate_markdown_dashboard(comparison_results, target_date, output_dir)

    logger.info("======================================================================")
    logger.info(f"   SHADOW RUN COMPLETE: {len(comparison_results)}/{len(tickers)} PROCESSED")
    logger.info("======================================================================")
    return 0


def main():
    parser = argparse.ArgumentParser(description="IBKR GEX/DEX Shadow Pipeline Runner")
    parser.add_argument("--ticker", type=str, help="Single ticker to run (e.g. SPY)")
    parser.add_argument("--tickers", type=str, help="Comma-separated list of tickers")
    parser.add_argument("--date", type=str, help="Target date YYYY-MM-DD")
    parser.add_argument("--strike-range", type=int, default=25, help="Strikes above/below ATM spot (default: 25)")
    parser.add_argument("--dry-run", action="store_true", help="Skip DB writes")
    parser.add_argument("--live-te", action="store_true", help="Query live TradingEdge API for fresh strike distribution")

    args = parser.parse_args()

    tickers = None
    if args.ticker:
        tickers = [args.ticker.strip().upper()]
    elif args.tickers:
        tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]

    sys.exit(run_shadow_pipeline(
        tickers=tickers,
        target_date_str=args.date,
        dry_run=args.dry_run,
        live_te=args.live_te,
        strike_range=args.strike_range
    ))


if __name__ == "__main__":
    main()
