#!/usr/bin/env python3
"""
Stage 0 Pre-Flight Diagnostic: IBKR Stack, Gateway Socket & Market Data Plan Auditor.

Verifies:
1. Python interpreter & required quantitative libraries (ib_insync, numpy, pandas, sqlalchemy).
2. MainConfig (.env) IBKR Gateway host and port configuration.
3. Raw TCP socket reachability and SafeIBConnection API handshake (clientId pool 90..94).
4. US Equity Level 1 Market Data subscription (SPY live vs delayed vs Error 10089/10090/354).
5. OPRA US Options Level 1 API subscription (reqSecDefOptParams + tick 101 OI + tick 106 modelGreeks).
6. CBOE Broad Index Options (SPX/SPXW) chain access.
"""

import os
import sys
import math
import time
import socket
import asyncio
import argparse
from pathlib import Path
from typing import Dict, Any, List, Optional

# Ensure common-lib is on sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
for candidate in [
    ROOT_DIR / "common-lib",
    ROOT_DIR / "common_lib",
    Path("/volume2/homes/rachardv/git-repos/master/common-lib"),
]:
    if candidate.exists() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))


def _is_valid_num(val: Any) -> bool:
    """Returns True if val is a finite number strictly > 0 (and not IBKR's -1 or 1.797e308 sentinel)."""
    if val is None:
        return False
    try:
        f = float(val)
        return not math.isnan(f) and not math.isinf(f) and 0.0 < f < 1e100
    except (TypeError, ValueError):
        return False


def check_python_stack() -> Dict[str, Any]:
    """Check 1: Verifies Python environment, event loop safety, and required libraries."""
    result: Dict[str, Any] = {
        "check": "1. Python & Quant Package Stack",
        "executable": sys.executable,
        "python_version": sys.version.split()[0],
        "packages": {},
        "alternate_interpreters": [],
        "status": "PASS",
        "detail": "",
    }

    # Ensure asyncio event loop exists before importing ib_insync (Python 3.13/3.14 safety)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())

    required_pkgs = ["ib_insync", "numpy", "pandas", "sqlalchemy", "pydantic"]
    missing = []
    for pkg in required_pkgs:
        try:
            mod = __import__(pkg)
            ver = getattr(mod, "__version__", "installed")
            result["packages"][pkg] = str(ver)
        except Exception as exc:
            result["packages"][pkg] = f"MISSING ({type(exc).__name__})"
            missing.append(pkg)

    if missing:
        result["status"] = "FAIL"
        # Search known alternate Python interpreters on Windows / Synology NAS
        alt_candidates = [
            Path(r"C:\Users\racha\AppData\Local\Programs\Python\Python313\python.exe"),
            Path("/volume2/homes/rachardv/venvs/quant-pipelines/bin/python"),
        ]
        for alt in alt_candidates:
            if alt.exists() and str(alt).lower() != str(Path(sys.executable)).lower():
                result["alternate_interpreters"].append(str(alt))

        alt_msg = (
            f" Try running with: & '{result['alternate_interpreters'][0]}'"
            if result["alternate_interpreters"]
            else ""
        )
        result["detail"] = f"Missing packages in {sys.executable}: {', '.join(missing)}.{alt_msg}"
    else:
        result["detail"] = (
            f"All core packages present (ib_insync={result['packages']['ib_insync']}, "
            f"numpy={result['packages']['numpy']}). Pure numpy+math.erf BSM ready."
        )
    return result


def check_env_config(config: Optional[Any] = None) -> Dict[str, Any]:
    """Check 2: Validates MainConfig (.env) IBKR Gateway parameters."""
    result: Dict[str, Any] = {
        "check": "2. MainConfig & .env Parameters",
        "host": None,
        "port": None,
        "status": "PASS",
        "detail": "",
        "config_obj": None,
    }
    try:
        if config is None:
            from common_lib.config.main_config import load_config
            config = load_config()
        host = getattr(config, "synology_main_ip", None)
        port = getattr(config, "ibkr_gateway_port", None)
        result["host"] = host
        result["port"] = int(port) if port is not None else None
        result["config_obj"] = config
        if not host or not port:
            result["status"] = "FAIL"
            result["detail"] = "SYNOLOGY_MAIN_IP or IBKR_GATEWAY_PORT missing in .env"
        else:
            result["detail"] = f"Configured target IBKR Gateway: {host}:{port}"
    except Exception as exc:
        result["status"] = "FAIL"
        result["detail"] = f"Failed to load MainConfig: {exc}"
    return result


def check_tcp_reachability(host: str, port: int, timeout: float = 2.5) -> Dict[str, Any]:
    """
    Check 3a: Fast raw TCP + IBKR v100 wire-header probe to distinguish:
      - Port closed (container down)
      - Port open via Docker/socat proxy, but internal IB Gateway is logged out / 2FA pending / IP untrusted (immediate EOF)
      - Port open and IBKR API actively speaking v100 wire protocol
    """
    result: Dict[str, Any] = {
        "check": "3a. IBKR Gateway TCP & Wire Protocol",
        "status": "PASS",
        "detail": "",
        "wire_alive": False,
    }
    try:
        with socket.create_connection((host, int(port)), timeout=timeout) as sock:
            sock.settimeout(1.5)
            # Send standard IBKR v100..176 handshake probe
            sock.sendall(b"API\x00\x00\x00\x00\x09v100..176")
            data = sock.recv(64)
            if not data:
                result["status"] = "FAIL"
                result["detail"] = (
                    f"TCP {host}:{port} is OPEN (Docker/socat listening), but IB Gateway immediately closed "
                    f"the socket (0 bytes / EOF). Either: (1) IB Gateway is logged out / waiting for 2FA IB Key "
                    f"login, or (2) 'Allow connections from localhost only' is enabled without your PC's LAN IP "
                    f"in 'Trusted IPs'."
                )
            else:
                result["wire_alive"] = True
                result["detail"] = f"TCP socket {host}:{port} is OPEN and speaking IBKR v100 wire protocol ({len(data)} bytes)."
    except ConnectionResetError:
        result["status"] = "FAIL"
        result["detail"] = (
            f"TCP {host}:{port} accepted connection then reset (RST). "
            f"IB Gateway inside container is likely logged out (2FA required) or rejecting untrusted LAN IP."
        )
    except Exception as exc:
        result["status"] = "FAIL"
        result["detail"] = (
            f"TCP connection to {host}:{port} refused/timed out ({exc}). "
            f"Ensure IB Gateway / TWS is running and API port {port} is enabled."
        )
    return result


def run_ibkr_live_probes(
    host: str,
    port: int,
    base_client_id: int = 90,
    timeout: float = 6.0,
    wait_seconds: float = 2.0,
    ib_instance: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """
    Executes Checks 3b, 4, 5, and 6 inside SafeIBConnection:
      - 3b: API Handshake & Managed Accounts
      - 4:  US Equity L1 Market Data (SPY)
      - 5:  OPRA US Options L1 Market Data (SPY Option Chain + Tick 101 OI + Tick 106 Greeks)
      - 6:  CBOE Broad Index Options (SPX Chain Access)
    """
    from common_lib.connectors.ibkr import SafeIBConnection

    try:
        from ib_insync import Stock, Option, Index
    except ImportError:
        Stock = None
        Option = None
        Index = None

    results: List[Dict[str, Any]] = []
    captured_errors: List[Dict[str, Any]] = []

    try:
        with SafeIBConnection(
            host=host,
            port=port,
            base_client_id=base_client_id,
            max_retries=3,
            timeout=timeout,
            ib_instance=ib_instance,
        ) as ib:
            def on_error(reqId, errorCode, errorString, contract):
                captured_errors.append({
                    "reqId": reqId,
                    "code": errorCode,
                    "msg": errorString,
                    "symbol": getattr(contract, "symbol", "") if contract else "",
                })

            if hasattr(ib, "errorEvent"):
                try:
                    ib.errorEvent += on_error
                except TypeError:
                    if isinstance(ib.errorEvent, list):
                        ib.errorEvent.append(on_error)

            accounts = ib.managedAccounts() if hasattr(ib, "managedAccounts") else []
            results.append({
                "check": "3b. IBKR API Handshake & Account Auth",
                "status": "PASS",
                "detail": f"Connected via SafeIBConnection (Accounts: {accounts})",
            })

            # --- CHECK 4: US Equity L1 Market Data (SPY) ---
            spy_spot = 0.0
            spy_con_id = 0
            try:
                spy_contract = Stock("SPY", "SMART", "USD") if Stock else None
                qualified = ib.qualifyContracts(spy_contract) if spy_contract else []
                if qualified:
                    spy_con_id = getattr(qualified[0], "conId", 0) or 0
                    if hasattr(ib, "reqMarketDataType"):
                        ib.reqMarketDataType(1)  # Request Live L1 first
                    ticker_spy = ib.reqMktData(spy_contract, "", False, False)
                    if hasattr(ib, "sleep"):
                        ib.sleep(min(wait_seconds, 1.5))

                    price = getattr(ticker_spy, "marketPrice", lambda: 0.0)()
                    close_p = getattr(ticker_spy, "close", 0.0)
                    last_p = getattr(ticker_spy, "last", 0.0)
                    for candidate_p in (price, last_p, close_p):
                        if _is_valid_num(candidate_p):
                            spy_spot = float(candidate_p)
                            break

                    if hasattr(ib, "cancelMktData"):
                        ib.cancelMktData(spy_contract)

                    sub_errs = [
                        e for e in captured_errors
                        if e["code"] in (354, 10089, 10090, 10167)
                    ]
                    if spy_spot > 0 and not sub_errs:
                        results.append({
                            "check": "4. US Equity L1 Data Plan (SPY)",
                            "status": "PASS",
                            "detail": f"SPY quote received: ${spy_spot:.2f} (conId={spy_con_id})",
                        })
                    elif spy_spot > 0 and sub_errs:
                        results.append({
                            "check": "4. US Equity L1 Data Plan (SPY)",
                            "status": "WARN",
                            "detail": (
                                f"SPY price=${spy_spot:.2f} available via close/delayed, "
                                f"but IBKR reported: {sub_errs[0]['code']} - {sub_errs[0]['msg']}"
                            ),
                        })
                    else:
                        err_summary = (
                            f"{sub_errs[0]['code']}: {sub_errs[0]['msg']}"
                            if sub_errs
                            else "No quote returned"
                        )
                        results.append({
                            "check": "4. US Equity L1 Data Plan (SPY)",
                            "status": "FAIL",
                            "detail": f"Unable to fetch SPY spot price ({err_summary}).",
                        })
                else:
                    results.append({
                        "check": "4. US Equity L1 Data Plan (SPY)",
                        "status": "FAIL",
                        "detail": "qualifyContracts(Stock('SPY')) returned empty.",
                    })
            except Exception as eq_exc:
                results.append({
                    "check": "4. US Equity L1 Data Plan (SPY)",
                    "status": "FAIL",
                    "detail": f"Exception during SPY equity check: {eq_exc}",
                })

            # --- CHECK 5: OPRA US Options Level 1 API Subscription (Chain + OI + Greeks) ---
            try:
                captured_errors.clear()
                chains = (
                    ib.reqSecDefOptParams("SPY", "", "STK", spy_con_id)
                    if spy_con_id
                    else []
                )
                smart_chain = next(
                    (c for c in chains if getattr(c, "exchange", "") == "SMART"),
                    chains[0] if chains else None,
                )
                if not smart_chain:
                    results.append({
                        "check": "5. OPRA US Options Data Plan (OI & Greeks)",
                        "status": "FAIL",
                        "detail": "reqSecDefOptParams('SPY') returned 0 option chains.",
                    })
                else:
                    exps = sorted(list(getattr(smart_chain, "expirations", [])))
                    strikes = sorted(list(getattr(smart_chain, "strikes", [])))
                    ref_spot = spy_spot if spy_spot > 0 else (strikes[len(strikes) // 2] if strikes else 580.0)
                    atm_strike = min(strikes, key=lambda k: abs(k - ref_spot)) if strikes else 580.0
                    target_exp = exps[min(1, len(exps) - 1)] if exps else ""

                    opt_contract = (
                        Option("SPY", target_exp, atm_strike, "C", "SMART")
                        if Option
                        else None
                    )
                    if opt_contract:
                        ib.qualifyContracts(opt_contract)
                        opt_ticker = ib.reqMktData(opt_contract, "100,101,106", False, False)
                        if hasattr(ib, "sleep"):
                            ib.sleep(wait_seconds)

                        call_oi = getattr(opt_ticker, "callOpenInterest", None)
                        put_oi = getattr(opt_ticker, "putOpenInterest", None)
                        model_greeks = getattr(opt_ticker, "modelGreeks", None)
                        gamma_val = getattr(model_greeks, "gamma", None) if model_greeks else None
                        iv_val = getattr(model_greeks, "impliedVol", None) if model_greeks else None

                        if hasattr(ib, "cancelMktData"):
                            ib.cancelMktData(opt_contract)

                        opt_sub_errs = [
                            e for e in captured_errors
                            if e["code"] in (354, 10089, 10090)
                        ]
                        has_oi = _is_valid_num(call_oi) or _is_valid_num(put_oi)
                        has_greeks = _is_valid_num(gamma_val) or _is_valid_num(iv_val)

                        if opt_sub_errs:
                            results.append({
                                "check": "5. OPRA US Options Data Plan (OI & Greeks)",
                                "status": "FAIL",
                                "detail": (
                                    f"Missing OPRA API subscription! IBKR Error {opt_sub_errs[0]['code']}: "
                                    f"{opt_sub_errs[0]['msg']}. Enable 'OPRA (US Options Exchanges) L1' in IBKR Client Portal."
                                ),
                            })
                        elif has_oi and has_greeks:
                            results.append({
                                "check": "5. OPRA US Options Data Plan (OI & Greeks)",
                                "status": "PASS",
                                "detail": (
                                    f"Verified SPY {target_exp} ${atm_strike}C: "
                                    f"callOI={call_oi}, gamma={gamma_val:.6f}, IV={iv_val:.4f}"
                                ),
                            })
                        elif has_oi or has_greeks:
                            results.append({
                                "check": "5. OPRA US Options Data Plan (OI & Greeks)",
                                "status": "WARN",
                                "detail": (
                                    f"Partial option data on SPY {target_exp} ${atm_strike}C "
                                    f"(callOI={call_oi}, gamma={gamma_val}, IV={iv_val}). "
                                    f"Outside RTH (9:30-16:00 ET), live modelGreeks may require BSM fallback."
                                ),
                            })
                        else:
                            results.append({
                                "check": "5. OPRA US Options Data Plan (OI & Greeks)",
                                "status": "WARN",
                                "detail": (
                                    f"Chain metadata OK ({len(exps)} exps, {len(strikes)} strikes), "
                                    f"but OI/Greeks ticks did not populate within {wait_seconds}s "
                                    f"(market may be closed or OPRA L1 stream inactive)."
                                ),
                            })
            except Exception as opt_exc:
                results.append({
                    "check": "5. OPRA US Options Data Plan (OI & Greeks)",
                    "status": "FAIL",
                    "detail": f"Exception during OPRA option check: {opt_exc}",
                })

            # --- CHECK 6: Broad Index Options (SPX / CBOE) ---
            try:
                spx_contract = Index("SPX", "CBOE", "USD") if Index else None
                qual_spx = ib.qualifyContracts(spx_contract) if spx_contract else []
                spx_con_id = getattr(qual_spx[0], "conId", 0) if qual_spx else 0
                if spx_con_id:
                    spx_chains = ib.reqSecDefOptParams("SPX", "", "IND", spx_con_id)
                    if spx_chains:
                        results.append({
                            "check": "6. CBOE Index Options Chain (SPX/SPXW)",
                            "status": "PASS",
                            "detail": f"SPX qualified (conId={spx_con_id}) with {len(spx_chains)} option chain(s).",
                        })
                    else:
                        results.append({
                            "check": "6. CBOE Index Options Chain (SPX/SPXW)",
                            "status": "WARN",
                            "detail": "SPX qualified, but reqSecDefOptParams returned 0 chains.",
                        })
                else:
                    results.append({
                        "check": "6. CBOE Index Options Chain (SPX/SPXW)",
                        "status": "WARN",
                        "detail": "Could not qualify Index('SPX', 'CBOE') — CBOE Index data plan may be required for SPX.",
                    })
            except Exception as spx_exc:
                results.append({
                    "check": "6. CBOE Index Options Chain (SPX/SPXW)",
                    "status": "WARN",
                    "detail": f"SPX check warning: {spx_exc}",
                })

    except Exception as conn_exc:
        results.append({
            "check": "3b. IBKR API Handshake & Account Auth",
            "status": "FAIL",
            "detail": f"SafeIBConnection failed: {conn_exc}",
        })

    return results


def run_stage0_diagnostics(
    config: Optional[Any] = None,
    ib_instance: Optional[Any] = None,
    skip_network: bool = False,
) -> Dict[str, Any]:
    """Runs the complete Stage 0 diagnostic battery and returns structured report."""
    checks: List[Dict[str, Any]] = []

    # 1. Python Stack
    stack_res = check_python_stack()
    checks.append(stack_res)

    # 2. Config (.env)
    cfg_res = check_env_config(config=config)
    checks.append({
        "check": cfg_res["check"],
        "status": cfg_res["status"],
        "detail": cfg_res["detail"],
    })

    host = cfg_res.get("host")
    port = cfg_res.get("port")

    if not skip_network and host and port and stack_res["status"] == "PASS":
        if ib_instance is None:
            tcp_res = check_tcp_reachability(host, port)
            checks.append(tcp_res)
            if tcp_res["status"] == "PASS":
                checks.extend(run_ibkr_live_probes(host, port))
        else:
            checks.extend(run_ibkr_live_probes(host, port, ib_instance=ib_instance))

    overall_ok = all(c["status"] in ("PASS", "WARN") for c in checks) and any(
        c["status"] == "PASS" for c in checks
    )
    has_fail = any(c["status"] == "FAIL" for c in checks)
    return {
        "overall_status": "FAIL" if has_fail else "PASS",
        "ready_for_stage1": not has_fail and overall_ok,
        "checks": checks,
    }


def print_diagnostic_report(report: Dict[str, Any]) -> None:
    """Prints a clean, terminal-formatted Stage 0 Pre-Flight Scorecard."""
    print("=" * 88)
    print(" STAGE 0 PRE-FLIGHT DIAGNOSTIC: IBKR STACK & MARKET DATA SUBSCRIPTIONS")
    print("=" * 88)
    for item in report["checks"]:
        badge = (
            "[PASS]" if item["status"] == "PASS"
            else ("[WARN]" if item["status"] == "WARN" else "[FAIL]")
        )
        print(f" {badge:<7} {item['check']:<42} | {item['detail']}")
    print("-" * 88)
    print(f" OVERALL VERDICT: {report['overall_status']} (Ready for Stage 1: {report['ready_for_stage1']})")
    print("=" * 88)

    if not report["ready_for_stage1"]:
        print("\n[REMEDIATION CHECKLIST]")
        print(" 1. Python Venv: Run using Python 3.13 ('C:\\Users\\racha\\AppData\\Local\\Programs\\Python\\Python313\\python.exe')")
        print("    or Synology NAS venv ('/volume2/homes/rachardv/venvs/quant-pipelines/bin/python').")
        print(" 2. IBKR Gateway: Ensure IB Gateway / TWS container is running on SYNOLOGY_MAIN_IP:IBKR_GATEWAY_PORT")
        print("    with 'Enable ActiveX and Socket Clients' checked.")
        print(" 3. IBKR Data Plan (Client Portal -> Settings -> Market Data Subscriptions):")
        print("    - Required for Options OI & Greeks: 'OPRA (US Options Exchanges) L1' ($1.50/mo, waived w/ $20 comm)")
        print("    - Required for US Equities: 'US Equity and Options Add-On Streaming Bundle' or 'US Securities Snapshot'")


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 0 Pre-Flight IBKR Stack & Data Plan Diagnostic")
    parser.add_argument("--skip-network", action="store_true", help="Only check Python stack and .env config")
    args = parser.parse_args()

    report = run_stage0_diagnostics(skip_network=args.skip_network)
    print_diagnostic_report(report)
    return 0 if report["ready_for_stage1"] else 1


if __name__ == "__main__":
    sys.exit(main())
