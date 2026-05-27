#!/usr/bin/env python3
"""Batch scoring CLI for institutional multi-factor scoring engine.

Scores top-N stocks from the market using the multi-factor scoring model
with parallel processing and strategy preset support.

Usage:
    # Score top 20 stocks using default institutional strategy
    python scripts/score_cli.py --top 20

    # Score top 50 using momentum strategy
    python scripts/score_cli.py --top 50 --strategy momentum

    # Score with custom weights
    python scripts/score_cli.py --top 30 --weights '{"main_flow":0.5,"trend":0.3,"volume_price":0.15,"sentiment":0.05}'

    # Output to JSON file
    python scripts/score_cli.py --top 50 --output results.json

    # Score specific stock list from file
    python scripts/score_cli.py --codes-file stock_list.txt

Examples:
    python scripts/score_cli.py --top 20 --strategy institutional --output top20_institutional.json
    python scripts/score_cli.py --top 30 --strategy momentum --verbose
    python scripts/score_cli.py --codes 000001 000002 600519 --strategy value
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

# Ensure scripts directory is in path
scripts_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(scripts_dir))

from scorer import score_batch, DEFAULT_WEIGHTS
from score_presets import validate_weights, get_strategy, STRATEGIES
from institutional_tracker import extract_institutional_signals
from async_data_fetcher import (
    get_all_stocks_cached,
    get_stock_history_cached,
    get_stock_quote_cached,
)
from indicators import latest_indicator_snapshot
from db_adapter import get_all_stocks


# ---------------------------------------------------------------------------
# Data fetching helpers
# ---------------------------------------------------------------------------

def fetch_stock_data(
    code: str,
    days: int = 90,
) -> tuple[str, dict[str, Any], dict[str, Any] | None, str]:
    """Fetch indicator snapshot and institutional signals for one stock.

    Returns:
        (code, indicators_dict, inst_signals_or_None, stock_name)
    """
    name = code
    try:
        history = get_stock_history_cached(code, days=days)
        if history.empty:
            return code, {}, None, name

        quote = get_stock_quote_cached(code, max_age_seconds=60)
        if quote:
            name = quote.name

        snapshot = latest_indicator_snapshot(history)
        indicators = {}
        if snapshot:
            indicators = {
                "close": snapshot.close,
                "change_percent": quote.change_percent if quote else None,
                "rsi14": snapshot.rsi14,
                "k": snapshot.k,
                "d": snapshot.d,
                "macd_dif": snapshot.macd_dif,
                "macd_hist": snapshot.macd_hist,
                "ma5": snapshot.ma5,
                "ma10": snapshot.ma10,
                "ma20": snapshot.ma20,
                "ma60": snapshot.ma60,
                "volume_ratio": snapshot.volume_ratio,
                "boll_upper": snapshot.boll_upper,
                "boll_middle": snapshot.boll_middle,
                "boll_lower": snapshot.boll_lower,
                "turnover_rate": None,
            }
            # Compute turnover rate from volume
            if not history.empty and "volume" in history.columns:
                avg_vol = history["volume"].tail(20).mean()
                curr_vol = history["volume"].iloc[-1] if len(history) > 0 else 0
                if avg_vol and avg_vol > 0:
                    indicators["turnover_rate"] = (curr_vol / avg_vol - 1) * 100

        inst = extract_institutional_signals(code, days=20)
        return code, indicators, inst, name
    except Exception as exc:
        return code, {}, None, name


def parallel_fetch(
    codes: list[str],
    max_workers: int = 20,
    days: int = 90,
) -> tuple[dict[str, dict], dict, dict[str, str]]:
    """Parallel fetch for multiple stocks.

    Returns:
        (code_to_indicators, code_to_inst, code_to_name)
    """
    code_to_indicators: dict[str, dict] = {}
    code_to_inst: dict[str, Any] = {}
    code_to_name: dict[str, str] = {}

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(fetch_stock_data, code, days): code for code in codes
        }
        for future in concurrent.futures.as_completed(futures):
            code, ind, inst, name = future.result()
            if ind:
                code_to_indicators[code] = ind
                code_to_name[code] = name
                if inst:
                    code_to_inst[code] = inst

    return code_to_indicators, code_to_inst, code_to_name


# ---------------------------------------------------------------------------
# Main scoring logic
# ---------------------------------------------------------------------------

def score_top_n(
    top_n: int = 20,
    scan_limit: int = 100,
    strategy: str = "institutional",
    custom_weights: Optional[dict[str, float]] = None,
    days: int = 90,
    max_workers: int = 20,
    verbose: bool = False,
) -> list[dict[str, Any]]:
    """Score top-N market stocks with parallel processing.

    Args:
        top_n: Number of top results to return
        scan_limit: How many stocks to scan from market
        strategy: Strategy preset id
        custom_weights: Override weights dict
        days: Days of history for indicators
        max_workers: Max parallel workers
        verbose: Print progress

    Returns:
        List of scored stock dicts sorted by total_score desc
    """
    t0 = time.time()

    # Resolve weights
    if custom_weights:
        vr = validate_weights(custom_weights)
        if not vr.valid:
            raise ValueError(f"Invalid weights: {vr.error}")
        weights = vr.normalized
    elif strategy:
        strat = get_strategy(strategy)
        if strat is None:
            raise ValueError(f"Unknown strategy: '{strategy}'. Available: {list(STRATEGIES.keys())}")
        weights = strat["weights"]
        if verbose:
            print(f"Using strategy: {strat['name']}")
            print(f"  Weights: {weights}")
    else:
        weights = DEFAULT_WEIGHTS
        if verbose:
            print(f"Using default weights: {weights}")

    # Get stock list
    stocks = get_all_stocks()[:scan_limit]
    codes = [s.code for s in stocks]

    if verbose:
        print(f"Scanning {len(codes)} stocks (limit={scan_limit})...")

    # Parallel fetch
    fetch_start = time.time()
    code_to_ind, code_to_inst, code_to_name = parallel_fetch(
        codes, max_workers=max_workers, days=days
    )
    fetch_elapsed = time.time() - fetch_start

    if verbose:
        print(f"Fetched {len(code_to_ind)} stocks in {fetch_elapsed:.1f}s")

    # Score
    score_start = time.time()
    results = score_batch(
        code_to_indicators=code_to_ind,
        code_to_inst=code_to_inst,
        code_to_name=code_to_name,
        weights=weights,
    )
    score_elapsed = time.time() - score_start

    total_elapsed = time.time() - t0

    # Format output
    output = [s.to_dict() for s in results[:top_n]]

    if verbose:
        print(f"Scored {len(results)} stocks in {score_elapsed:.2f}s")
        print(f"Total time: {total_elapsed:.1f}s")
        print(f"\nTop {len(output)} results:")
        for i, s in enumerate(output, 1):
            print(f"  {i:2d}. {s['code']} {s['name']:<8s} "
                  f"Score={s['total_score']:.1f} "
                  f"(主={s['main_score']:.1f} 趋={s['trend_score']:.1f} "
                  f"量={s['volume_price_score']:.1f} 情={s['sentiment_score']:.1f})")

    return output


def score_codes(
    codes: list[str],
    strategy: str = "institutional",
    custom_weights: Optional[dict[str, float]] = None,
    days: int = 90,
    max_workers: int = 20,
    verbose: bool = False,
) -> list[dict[str, Any]]:
    """Score a specific list of stock codes.

    Returns sorted list by total_score desc.
    """
    t0 = time.time()

    # Resolve weights
    if custom_weights:
        vr = validate_weights(custom_weights)
        if not vr.valid:
            raise ValueError(f"Invalid weights: {vr.error}")
        weights = vr.normalized
    elif strategy:
        strat = get_strategy(strategy)
        if strat is None:
            raise ValueError(f"Unknown strategy: '{strategy}'")
        weights = strat["weights"]
    else:
        weights = DEFAULT_WEIGHTS

    code_to_ind, code_to_inst, code_to_name = parallel_fetch(
        codes, max_workers=max_workers, days=days
    )

    results = score_batch(
        code_to_indicators=code_to_ind,
        code_to_inst=code_to_inst,
        code_to_name=code_to_name,
        weights=weights,
    )

    if verbose:
        print(f"Scored {len(codes)} codes in {time.time() - t0:.1f}s")

    return [s.to_dict() for s in results]


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Batch scoring CLI for institutional multi-factor scoring engine.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--top", "-n", type=int, default=0,
        help="Score top N stocks by market cap (default: 0=disabled)"
    )
    parser.add_argument(
        "--codes", nargs="+",
        help="Specific stock codes to score (space-separated)"
    )
    parser.add_argument(
        "--codes-file",
        help="File containing stock codes (one per line, # for comments)"
    )
    parser.add_argument(
        "--strategy", "-s",
        choices=["institutional", "momentum", "value", "technical"],
        default="institutional",
        help="Scoring strategy preset (default: institutional)"
    )
    parser.add_argument(
        "--weights", "-w",
        help="Custom weights as JSON string, e.g. '{\"main_flow\":0.5,\"trend\":0.3,\"volume_price\":0.15,\"sentiment\":0.05}'"
    )
    parser.add_argument(
        "--output", "-o",
        help="Output file path (JSON). If not provided, prints to stdout."
    )
    parser.add_argument(
        "--days", type=int, default=90,
        help="Days of history for indicators (default: 90)"
    )
    parser.add_argument(
        "--scan-limit", type=int, default=100,
        help="Max stocks to scan when using --top (default: 100)"
    )
    parser.add_argument(
        "--max-workers", type=int, default=20,
        help="Max parallel workers (default: 20)"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Print verbose progress output"
    )
    parser.add_argument(
        "--list-strategies", action="store_true",
        help="List available strategy presets and exit"
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    # List strategies
    if args.list_strategies:
        print("Available scoring strategies:\n")
        for key, strat in STRATEGIES.items():
            print(f"  [{key}] {strat['name']}")
            print(f"         {strat['description'][:80]}")
            print(f"         Weights: {strat['weights']}")
            print(f"         For: {strat['suitable_for']}")
            print()
        return 0

    # Parse custom weights
    custom_weights = None
    if args.weights:
        try:
            custom_weights = json.loads(args.weights)
        except json.JSONDecodeError as exc:
            print(f"ERROR: Invalid weights JSON: {exc}", file=sys.stderr)
            return 1

    # Parse codes
    codes: list[str] = []
    if args.codes:
        codes = args.codes
    elif args.codes_file:
        path = Path(args.codes_file)
        if not path.exists():
            print(f"ERROR: File not found: {path}", file=sys.stderr)
            return 1
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                codes.append(line)
        if not codes:
            print("ERROR: No codes found in file", file=sys.stderr)
            return 1
    elif args.top > 0:
        # Top-N mode: handled below
        pass
    else:
        parser.print_help()
        print("\nERROR: Must specify --top, --codes, or --codes-file", file=sys.stderr)
        return 1

    # Execute
    try:
        if args.top > 0:
            results = score_top_n(
                top_n=args.top,
                scan_limit=args.scan_limit,
                strategy=args.strategy,
                custom_weights=custom_weights,
                days=args.days,
                max_workers=args.max_workers,
                verbose=args.verbose,
            )
        else:
            results = score_codes(
                codes=codes,
                strategy=args.strategy,
                custom_weights=custom_weights,
                days=args.days,
                max_workers=args.max_workers,
                verbose=args.verbose,
            )

        # Build output
        output = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "strategy": args.strategy,
            "weights": custom_weights or get_strategy(args.strategy)["weights"] if args.strategy else DEFAULT_WEIGHTS,
            "count": len(results),
            "results": results,
        }

        if args.output:
            out_path = Path(args.output)
            out_path.write_text(json.dumps(output, indent=2, ensure_ascii=False))
            print(f"Results written to {out_path}")
        else:
            print(json.dumps(output, indent=2, ensure_ascii=False))

        return 0

    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
