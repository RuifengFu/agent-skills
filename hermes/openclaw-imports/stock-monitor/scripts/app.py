"""Flask web application for stock monitoring.

API Endpoints:
- GET /api/stocks - List all stocks with basic info
- GET /api/stock/<code> - Get detailed info for a specific stock
- GET /api/analyze/<code> - Analyze a stock and return signals
- GET /api/screen - Screen stocks based on filters
- GET /api/screen/fast - Fast async screening
- GET /api/db/stats - Get database statistics
- POST /api/db/sync - Trigger data synchronization

WebSocket Events:
- connect - Client connection
- disconnect - Client disconnection
- subscribe - Subscribe to stock codes
- unsubscribe - Unsubscribe from stock codes
- market_snapshot - Market-wide data broadcast
- quotes_update - Subscribed stocks update broadcast
"""

from __future__ import annotations

import os
import sys
import time
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

# Add scripts directory to path for imports
scripts_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(scripts_dir))

from flask import Flask, jsonify, request, render_template
from flask_socketio import SocketIO, emit
import pandas as pd

# Async data fetching with caching
from async_data_fetcher import (
    get_all_stocks_cached,
    get_stock_history_cached,
    get_stock_quote_cached,
    get_async_fetcher,
    AsyncDataFetcher,
)
from async_screener import (
    get_async_screener,
    AsyncScreener,
    screen_stocks_fast,
)
from db_adapter import (
    get_all_stocks,
    get_stock_history,
    get_stock_quote,
)
from analyzer import AnalysisResult, ScreenFilters, analyze_stock, screen_stock


def screen_stocks(
    filters: ScreenFilters,
    scan_limit: int = 100,
    result_limit: int = 50,
) -> list[AnalysisResult]:
    """Screen stocks based on filters using database cache.
    
    Args:
        filters: Screening filters to apply
        scan_limit: Maximum number of stocks to scan
        result_limit: Maximum number of results to return
        
    Returns:
        List of AnalysisResult for matching stocks
    """
    results: list[AnalysisResult] = []
    stocks = get_all_stocks()  # Use db_adapter version
    
    # Limit scan count
    stocks_to_scan = stocks[:scan_limit]
    
    for stock in stocks_to_scan:
        try:
            # Get historical data from database (fast!)
            history = get_stock_history(stock.code, days=90, prefer_db=True)
            if history.empty or len(history) < 30:
                continue
                
            # Check if stock matches filters
            if screen_stock(history, filters):
                # Analyze the stock
                result = analyze_stock(stock.code, history, stock.name)
                results.append(result)
                
                # Check result limit
                if len(results) >= result_limit:
                    break
        except Exception:
            # Skip stocks that fail to analyze
            continue
    
    return results
from data_publisher import get_data_publisher
from database import (
    init_database,
    get_db_stats,
    save_analysis_result,
    save_trading_signal,
    cleanup_old_data,
)

# SocketIO instance (initialized in create_app)
socketio: Optional[SocketIO] = None


def create_app() -> Flask:
    """Create and configure Flask application."""
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "templates"),
        static_folder=os.path.join(os.path.dirname(__file__), "..", "static"),
    )
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'stock-monitor-secret')

    # Initialize database
    init_database()

    @app.route("/")
    def index() -> str:
        """Render main dashboard page."""
        return render_template("index.html")

    @app.route("/help")
    def help_page() -> str:
        """Render help page."""
        from datetime import datetime
        return render_template("help.html", now=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    @app.route("/chart-advanced")
    def chart_advanced_page():
        """Serve advanced chart page."""
        from flask import send_from_directory
        return send_from_directory(os.path.join(os.path.dirname(__file__), "..", "static"), "chart-advanced.html")

    @app.route("/api/stocks")
    def api_stocks() -> tuple[Any, int]:
        """Get list of all stocks with basic info (cached)."""
        try:
            # Use cached version for better performance
            stocks = get_all_stocks_cached(max_age_seconds=3600)
            items = [asdict(s) for s in stocks]

            # Support pagination parameters from frontend
            page = int(request.args.get("page", 1))
            page_size = int(request.args.get("page_size", 30))
            query = request.args.get("q", "").strip().lower()

            # Filter by query if provided
            if query:
                items = [s for s in items if query in s["code"].lower() or query in s["name"].lower()]

            total = len(items)

            # Paginate
            start = (page - 1) * page_size
            end = start + page_size
            paginated_items = items[start:end]

            return jsonify({
                "ok": True,
                "items": paginated_items,
                "pagination": {"total": total, "page": page, "page_size": page_size}
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to fetch stocks: {exc}", 500)

    @app.route("/api/stock/<code>")
    def api_stock(code: str) -> tuple[Any, int]:
        """Get detailed information for a specific stock (cached)."""
        try:
            quote = get_stock_quote_cached(code, max_age_seconds=60)
            if quote is None:
                return _json_error(f"Stock not found: {code}", 404)

            # Also fetch latest indicator snapshot
            from indicators import latest_indicator_snapshot
            from async_data_fetcher import get_stock_history_cached

            history = get_stock_history_cached(code, days=90)
            snapshot = latest_indicator_snapshot(history) if not history.empty else None
            indicators = {}
            if snapshot:
                from dataclasses import asdict
                indicators = asdict(snapshot)

            return jsonify({
                "ok": True,
                "quote": {
                    "code": quote.code,
                    "name": quote.name,
                    "last_price": quote.last_price,
                    "change": quote.change,
                    "change_percent": quote.change_percent,
                    "volume": quote.volume,
                    "amount": quote.amount,
                    "high_price": quote.high_price,
                    "low_price": quote.low_price,
                    "open_price": quote.open_price,
                    "prev_close": quote.prev_close,
                },
                "indicators": indicators,
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to fetch stock {code}: {exc}", 500)

    @app.route("/api/analyze/<code>")
    def api_analyze(code: str) -> tuple[Any, int]:
        """Analyze a stock and return trading signals (with timeout protection)."""
        import concurrent.futures
        import functools
        
        def _analyze_with_timeout(stock_code: str) -> dict:
            """Internal analysis function with timeout."""
            # Fetch historical data (cached, prefer DB first)
            history = get_stock_history(stock_code, days=90, prefer_db=True)
            if history.empty:
                # Fallback to cache if DB is empty
                history = get_stock_history_cached(stock_code, days=90)
            
            if history.empty:
                raise ValueError(f"No historical data for {stock_code}")
            
            # Get stock name from quote (cached, 1 min TTL)
            quote = get_stock_quote_cached(stock_code, max_age_seconds=60)
            name = quote.name if quote else None
            
            # Analyze
            result = analyze_stock(stock_code, history, name)
            
            # Persist analysis result to database
            try:
                save_analysis_result(
                    code=result.code,
                    name=result.name,
                    recommendation=result.recommendation,
                    score=result.score,
                    latest_close=result.latest_close,
                    indicators=result.indicators,
                )
                # Persist signals
                for signal in result.signals:
                    save_trading_signal(
                        code=result.code,
                        signal_type=signal.name,
                        name=result.name,
                        value=signal.value,
                        direction=signal.signal,
                        message=signal.message,
                    )
            except Exception:
                # Don't fail if DB save fails
                pass
            
            return {
                "code": result.code,
                "name": result.name,
                "recommendation": result.recommendation,
                "score": result.score,
                "latest_close": result.latest_close,
                "signals": [asdict(s) for s in result.signals],
                "indicators": result.indicators,
            }
        
        try:
            # Execute with timeout (10 seconds)
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(_analyze_with_timeout, code)
                try:
                    result_data = future.result(timeout=10)
                    return jsonify({"ok": True, "result": result_data}), 200
                except concurrent.futures.TimeoutError:
                    return _json_error(
                        f"Analysis timeout for {code}. The stock data may be temporarily unavailable. "
                        "Please try again later or check if the stock code is valid.", 
                        504
                    )
                except Exception as exc:
                    return _json_error(f"Analysis failed for {code}: {exc}", 500)
        except Exception as exc:
            return _json_error(f"Analysis failed for {code}: {exc}", 500)

    @app.route("/api/stock/<code>/history")
    def api_stock_history(code: str) -> tuple[Any, int]:
        """Get historical OHLCV data for charting."""
        try:
            # Parse parameters
            days = int(request.args.get("days", "90"))
            timeframe = request.args.get("timeframe", "1D")
            
            # Validate days
            if days < 1 or days > 365:
                return _json_error("days must be between 1 and 365", 400)
            
            # Fetch historical data from database
            history = get_stock_history(code, days=days, prefer_db=True)
            
            if history.empty:
                # Try fetching from API if DB has no data
                history = get_stock_history_cached(code, days=days)
            
            if history.empty:
                return _json_error(f"No historical data for {code}", 404)
            
            # Convert to OHLCV format
            # Handle different column naming conventions
            def get_col(df, *candidates):
                for col in candidates:
                    if col in df.columns:
                        return df[col]
                return None
            
            ohlcv_data = []
            for _, row in history.iterrows():
                try:
                    # Get values for this row
                    o = float(row.get('open', 0))
                    h = float(row.get('high', 0))
                    l = float(row.get('low', 0))
                    c = float(row.get('close', 0))
                    v = float(row.get('volume', 0))
                    
                    # Skip rows with invalid data
                    if pd.isna(o) or pd.isna(h) or pd.isna(l) or pd.isna(c):
                        continue
                    
                    # Get date from the 'date' column (not index)
                    date_val = row.get('date')
                    if hasattr(date_val, 'strftime'):
                        timestamp = date_val.strftime('%Y-%m-%d')
                    else:
                        timestamp = str(date_val)
                    
                    ohlcv_data.append({
                        "timestamp": timestamp,
                        "open": round(o, 3),
                        "high": round(h, 3),
                        "low": round(l, 3),
                        "close": round(c, 3),
                        "volume": int(v) if not pd.isna(v) else 0,
                    })
                except (ValueError, TypeError):
                    continue
            
            return jsonify({
                "ok": True,
                "symbol": code,
                "timeframe": timeframe,
                "days": days,
                "data": ohlcv_data,
                "count": len(ohlcv_data),
            }), 200
            
        except Exception as exc:
            return _json_error(f"Failed to get history for {code}: {exc}", 500)

    @app.route("/api/screen")
    def api_screen() -> tuple[Any, int]:
        """Screen stocks based on filters (using precomputed indicators)."""
        try:
            start = time.time()
            
            # Parse filter parameters
            golden_cross = _parse_bool(request.args.get("golden_cross", "false"))
            death_cross = _parse_bool(request.args.get("death_cross", "false"))
            oversold = _parse_bool(request.args.get("oversold", "false"))
            overbought = _parse_bool(request.args.get("overbought", "false"))
            volume_spike = _parse_bool(request.args.get("volume_spike", "false"))
            result_limit = int(request.args.get("limit", "50"))

            # Use precomputed indicators for fast screening
            from indicator_cache import get_indicators_for_screening, get_latest_update_time
            
            results = get_indicators_for_screening(
                oversold=oversold,
                overbought=overbought,
                golden_cross=golden_cross,
                death_cross=death_cross,
                volume_spike=volume_spike,
                limit=result_limit
            )
            
            elapsed_ms = int((time.time() - start) * 1000)
            data_time = get_latest_update_time()

            return jsonify({
                "ok": True,
                "scanned": len(results) * 10,  # Estimated
                "matched": len(results),
                "elapsed_ms": elapsed_ms,
                "data_time": data_time,
                "items": [
                    {
                        "stock": {
                            "code": r.code,
                            "name": r.name,
                            "market": "SZSE" if r.code.startswith(("0", "3")) else "SSE",
                            "last_price": r.close,
                        },
                        "analysis": {
                            "recommendation": "buy" if r.golden_cross else "sell" if r.death_cross else "hold",
                            "score": 0,
                            "indicators": {
                                "ma5": r.ma5,
                                "ma10": r.ma10,
                                "ma20": r.ma20,
                                "ma60": r.ma60,
                                "rsi14": r.rsi14,
                                "j": r.j,
                                "volume_ratio": r.volume_ratio,
                            }
                        },
                    }
                    for r in results
                ],
            }), 200
        except Exception as exc:
            return _json_error(f"Screening failed: {exc}", 500)

    @app.route("/api/screen/fast")
    def api_screen_fast() -> tuple[Any, int]:
        """Fast async screening with performance metrics."""
        try:
            start = time.time()

            # Parse filter parameters
            filters = ScreenFilters(
                golden_cross=_parse_bool(request.args.get("golden_cross", "false")),
                death_cross=_parse_bool(request.args.get("death_cross", "false")),
                oversold=_parse_bool(request.args.get("oversold", "false")),
                overbought=_parse_bool(request.args.get("overbought", "false")),
                volume_spike=_parse_bool(request.args.get("volume_spike", "false")),
                breakout=_parse_bool(request.args.get("breakout", "false")),
                breakdown=_parse_bool(request.args.get("breakdown", "false")),
                volume_ratio_threshold=float(request.args.get("volume_ratio", "1.5")),
            )

            # Parse limits
            scan_limit = int(request.args.get("scan_limit", "100"))
            result_limit = int(request.args.get("limit", "50"))
            max_concurrent = int(request.args.get("concurrent", "5"))

            # Use async screener for fast concurrent processing
            results = screen_stocks_fast(
                filters=filters,
                scan_limit=scan_limit,
                result_limit=result_limit,
            )

            elapsed = time.time() - start

            return jsonify({
                "ok": True,
                "scanned": scan_limit,
                "matched": len(results),
                "elapsed_seconds": round(elapsed, 2),
                "items_per_second": round(scan_limit / elapsed, 2) if elapsed > 0 else 0,
                "items": [
                    {
                        "stock": {
                            "code": r.code,
                            "name": r.name,
                            "market": "SZSE" if r.code.startswith(("0", "3")) else "SSE",
                            "last_price": r.latest_close,
                        },
                        "analysis": {
                            "recommendation": r.recommendation,
                            "score": r.score,
                            "signals": [asdict(s) for s in r.signals],
                            "indicators": r.indicators,
                        },
                    }
                    for r in results
                ],
            }), 200
        except Exception as exc:
            return _json_error(f"Fast screening failed: {exc}", 500)

    @app.route("/api/db/stats")
    def api_db_stats() -> tuple[Any, int]:
        """Get database statistics."""
        try:
            stats = get_db_stats()
            return jsonify({
                "status": "ok",
                "stats": stats,
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to get DB stats: {exc}", 500)

    @app.route("/api/db/cleanup", methods=["POST"])
    def api_db_cleanup() -> tuple[Any, int]:
        """Clean up old database data."""
        try:
            deleted = cleanup_old_data()
            return jsonify({
                "status": "ok",
                "deleted": deleted,
            }), 200
        except Exception as exc:
            return _json_error(f"Cleanup failed: {exc}", 500)

    @app.route("/api/cache/preheat", methods=["POST"])
    def api_cache_preheat() -> tuple[Any, int]:
        """Preheat cache for specified stocks or hot stocks."""
        try:
            from cache_preheat import (
                preheat_hot_stocks,
                preheat_stocks,
                get_preheat_status,
            )
            
            data = request.get_json() or {}
            codes = data.get("codes", [])
            limit = data.get("limit", 100)
            include_history = data.get("include_history", True)
            include_indicators = data.get("include_indicators", True)
            include_quotes = data.get("include_quotes", True)
            
            if codes:
                # Preheat specific stocks
                stats = preheat_stocks(
                    codes=codes,
                    include_history=include_history,
                    include_indicators=include_indicators,
                    include_quotes=include_quotes,
                )
            else:
                # Preheat hot stocks
                stats = preheat_hot_stocks(
                    limit=limit,
                    include_history=include_history,
                    include_indicators=include_indicators,
                    include_quotes=include_quotes,
                )
            
            return jsonify({
                "status": "ok",
                "stats": stats,
            }), 200
        except Exception as exc:
            return _json_error(f"Cache preheat failed: {exc}", 500)

    @app.route("/api/cache/preheat/status")
    def api_cache_preheat_status() -> tuple[Any, int]:
        """Get cache preheat status."""
        try:
            from cache_preheat import get_preheat_status
            
            status = get_preheat_status()
            return jsonify({
                "status": "ok",
                "preheat": status,
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to get preheat status: {exc}", 500)

    # Start alert background scheduler on app startup
    try:
        from alert_scheduler import start_scheduler
        start_scheduler()
    except Exception:
        pass  # non-fatal if scheduler fails to start

    @app.route("/api/analyze/batch", methods=["POST"])
    def api_analyze_batch() -> tuple[Any, int]:
        """Analyze multiple stocks in batch with timeout protection."""
        import concurrent.futures
        
        try:
            data = request.get_json() or {}
            codes = data.get("codes", [])
            days = data.get("days", 90)
            max_concurrent = data.get("max_concurrent", 5)
            
            if not codes:
                return _json_error("codes parameter is required", 400)
            
            if len(codes) > 50:
                return _json_error("Maximum 50 stocks allowed per batch", 400)
            
            def analyze_one(stock_code: str) -> dict:
                """Analyze a single stock with error handling."""
                try:
                    # Fetch historical data (cached, prefer DB first)
                    history = get_stock_history(stock_code, days=days, prefer_db=True)
                    if history.empty:
                        history = get_stock_history_cached(stock_code, days=days)
                    
                    if history.empty:
                        return {
                            "code": stock_code,
                            "error": "No historical data available",
                        }
                    
                    # Get stock name
                    quote = get_stock_quote_cached(stock_code, max_age_seconds=60)
                    name = quote.name if quote else None
                    
                    # Analyze
                    result = analyze_stock(stock_code, history, name)
                    
                    # Persist to database
                    try:
                        save_analysis_result(
                            code=result.code,
                            name=result.name,
                            recommendation=result.recommendation,
                            score=result.score,
                            latest_close=result.latest_close,
                            indicators=result.indicators,
                        )
                    except Exception:
                        pass
                    
                    return {
                        "code": result.code,
                        "name": result.name,
                        "recommendation": result.recommendation,
                        "score": result.score,
                        "latest_close": result.latest_close,
                        "signals": [asdict(s) for s in result.signals],
                        "indicators": result.indicators,
                    }
                except Exception as e:
                    return {
                        "code": stock_code,
                        "error": str(e),
                    }
            
            # Execute with thread pool and timeout
            results = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_concurrent) as executor:
                future_to_code = {
                    executor.submit(analyze_one, code): code for code in codes
                }
                
                for future in concurrent.futures.as_completed(future_to_code, timeout=30):
                    try:
                        result = future.result(timeout=10)
                        results.append(result)
                    except concurrent.futures.TimeoutError:
                        code = future_to_code[future]
                        results.append({
                            "code": code,
                            "error": "Analysis timeout",
                        })
                    except Exception as e:
                        code = future_to_code[future]
                        results.append({
                            "code": code,
                            "error": str(e),
                        })
            
            # Count successes and failures
            successes = len([r for r in results if "error" not in r])
            failures = len([r for r in results if "error" in r])
            
            return jsonify({
                "ok": True,
                "total": len(codes),
                "success": successes,
                "failed": failures,
                "results": results,
            }), 200
            
        except Exception as exc:
            return _json_error(f"Batch analysis failed: {exc}", 500)

    # ---- Alert API -------------------------------------------------------

    @app.route("/api/alerts", methods=["GET"])
    def api_alerts_list() -> tuple[Any, int]:
        """List all alert rules."""
        try:
            from alert_engine import get_alert_engine
            rules = get_alert_engine().list_rules()
            return jsonify({
                "ok": True,
                "count": len(rules),
                "rules": [r.to_dict() for r in rules],
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to list rules: {exc}", 500)

    @app.route("/api/alerts", methods=["POST"])
    def api_alerts_create() -> tuple[Any, int]:
        """Create a new alert rule."""
        try:
            from alert_engine import get_alert_engine
            from alert_models import AlertRule
            data = request.get_json() or {}
            if not data.get("code"):
                return _json_error("stock code is required", 400)
            rule = AlertRule.from_dict(data)
            created = get_alert_engine().add_rule(rule)
            return jsonify({"ok": True, "rule": created.to_dict()}), 201
        except Exception as exc:
            return _json_error(f"Failed to create rule: {exc}", 500)

    @app.route("/api/alerts/<rule_id>", methods=["GET"])
    def api_alerts_get(rule_id: str) -> tuple[Any, int]:
        """Get a specific alert rule."""
        try:
            from alert_engine import get_alert_engine
            rule = get_alert_engine().get_rule(rule_id)
            if rule is None:
                return _json_error("Rule not found", 404)
            return jsonify({"ok": True, "rule": rule.to_dict()}), 200
        except Exception as exc:
            return _json_error(f"Failed to get rule: {exc}", 500)

    @app.route("/api/alerts/<rule_id>", methods=["PUT"])
    def api_alerts_update(rule_id: str) -> tuple[Any, int]:
        """Update an existing alert rule."""
        try:
            from alert_engine import get_alert_engine
            data = request.get_json() or {}
            updated = get_alert_engine().update_rule(rule_id, data)
            if updated is None:
                return _json_error("Rule not found", 404)
            return jsonify({"ok": True, "rule": updated.to_dict()}), 200
        except Exception as exc:
            return _json_error(f"Failed to update rule: {exc}", 500)

    @app.route("/api/alerts/<rule_id>", methods=["DELETE"])
    def api_alerts_delete(rule_id: str) -> tuple[Any, int]:
        """Delete an alert rule."""
        try:
            from alert_engine import get_alert_engine
            deleted = get_alert_engine().delete_rule(rule_id)
            if not deleted:
                return _json_error("Rule not found", 404)
            return jsonify({"ok": True}), 200
        except Exception as exc:
            return _json_error(f"Failed to delete rule: {exc}", 500)

    @app.route("/api/alerts/history", methods=["GET"])
    def api_alerts_history() -> tuple[Any, int]:
        """Get fired alert history."""
        try:
            from alert_engine import get_alert_engine
            limit = int(request.args.get("limit", 50))
            history = get_alert_engine().get_history(limit=limit)
            return jsonify({
                "ok": True,
                "count": len(history),
                "alerts": [h.to_dict() for h in history],
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to get history: {exc}", 500)

    @app.route("/api/alerts/check", methods=["POST"])
    def api_alerts_check() -> tuple[Any, int]:
        """Manually trigger an alert evaluation check."""
        try:
            from alert_scheduler import trigger_check_now
            count = trigger_check_now()
            return jsonify({
                "ok": True,
                "alerts_fired": count,
                "message": f"Check complete. {count} alert(s) triggered.",
            }), 200
        except Exception as exc:
            return _json_error(f"Alert check failed: {exc}", 500)

    @app.route("/api/alerts/clear", methods=["POST"])
    def api_alerts_clear() -> tuple[Any, int]:
        """Delete all alert rules."""
        try:
            from alert_engine import get_alert_engine
            count = get_alert_engine().clear_all_rules()
            return jsonify({"ok": True, "deleted": count}), 200
        except Exception as exc:
            return _json_error(f"Failed to clear rules: {exc}", 500)

    # ---- Scoring API -----------------------------------------------------

    @app.route("/api/score/strategies", methods=["GET"])
    def api_score_strategies() -> tuple[Any, int]:
        """List all available scoring strategy presets."""
        try:
            from score_presets import list_strategies
            strategies = list_strategies()
            return jsonify({
                "ok": True,
                "count": len(strategies),
                "strategies": strategies,
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to list strategies: {exc}", 500)

    @app.route("/api/score/stock", methods=["POST"])
    def api_score_stock_post() -> tuple[Any, int]:
        """Score a single stock (POST variant supports custom weights & strategy).

        Request body:
            code (str): Stock code (required)
            name (str, optional): Stock name
            strategy (str, optional): Preset strategy id (institutional/momentum/value/technical)
            weights (dict, optional): Custom weights (overrides strategy if provided)
            days (int, optional): History days for indicators (default 90)
        """
        try:
            from scorer import score_stock
            from score_presets import validate_weights, get_strategy
            from async_data_fetcher import get_stock_history_cached, get_stock_quote_cached
            from indicators import latest_indicator_snapshot, calculate_indicators
            from institutional_tracker import extract_institutional_signals

            data = request.get_json() or {}
            code = data.get("code")
            if not code:
                return _json_error("stock code is required", 400)

            strategy_id = data.get("strategy")
            custom_weights = data.get("weights")
            days = int(data.get("days", 90))

            # Resolve weights: custom > strategy > default
            weights = None
            if custom_weights:
                vr = validate_weights(custom_weights)
                if not vr.valid:
                    return _json_error(f"Invalid weights: {vr.error}", 400)
                weights = vr.normalized
            elif strategy_id:
                strat = get_strategy(strategy_id)
                if strat is None:
                    return _json_error(
                        f"Unknown strategy: '{strategy_id}'. "
                        f"Available: ['institutional', 'momentum', 'value', 'technical']",
                        400,
                    )
                weights = strat["weights"]
            # else: use DEFAULT_WEIGHTS from scorer module

            # Fetch data
            history = get_stock_history_cached(code, days=days)
            if history.empty:
                return _json_error(f"No historical data for {code}", 404)

            quote = get_stock_quote_cached(code, max_age_seconds=60)
            name = data.get("name") or (quote.name if quote else code)

            # Compute indicators
            snapshot = latest_indicator_snapshot(history)
            if snapshot is None:
                return _json_error("Failed to compute indicators", 500)

            indicators = {
                "close": snapshot.close,
                "change_percent": quote.change_percent if quote else None,
                "rsi14": snapshot.rsi14,
                "k": snapshot.k,
                "d": snapshot.d,
                "macd_dif": snapshot.macd_dif,
                "macd_dea": snapshot.macd_dea,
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

            # Fetch turnover rate from history
            if not history.empty and "volume" in history.columns:
                avg_vol = history["volume"].tail(20).mean()
                curr_vol = history["volume"].iloc[-1] if len(history) > 0 else 0
                if avg_vol and avg_vol > 0:
                    indicators["turnover_rate"] = (curr_vol / avg_vol - 1) * 100

            # Fetch institutional signals
            inst = extract_institutional_signals(code, days=20)

            # Score
            result = score_stock(
                code=code,
                name=name,
                indicators=indicators,
                inst_signals=inst,
                weights=weights,
            )

            resp = {"ok": True, **result.to_dict()}
            if strategy_id:
                resp["strategy"] = strategy_id
            if custom_weights:
                resp["weights_source"] = "custom"
            elif strategy_id:
                resp["weights_source"] = "preset"

            return jsonify(resp), 200

        except Exception as exc:
            return _json_error(f"Scoring failed: {exc}", 500)

    @app.route("/api/score/custom", methods=["POST"])
    def api_score_custom() -> tuple[Any, int]:
        """Score stocks with fully custom weight configuration.

        Request body:
            codes (list[str], required): List of stock codes (max 50)
            weights (dict, required): Custom weights for all 4 factors
            strategy (str, optional): Base strategy to fill missing weights
            days (int, optional): History days (default 90)
        """
        try:
            from scorer import score_batch
            from score_presets import validate_weights, get_strategy
            from async_data_fetcher import get_stock_history_cached, get_stock_quote_cached
            from indicators import latest_indicator_snapshot
            from institutional_tracker import extract_institutional_signals
            import concurrent.futures

            data = request.get_json() or {}
            codes = data.get("codes", [])
            weights_raw = data.get("weights")
            strategy_id = data.get("strategy", "institutional")
            days = int(data.get("days", 90))

            if not codes:
                return _json_error("codes parameter is required", 400)
            if len(codes) > 50:
                return _json_error("Maximum 50 stocks per request", 400)
            if not weights_raw:
                return _json_error("weights parameter is required", 400)

            # Validate and normalize weights
            vr = validate_weights(weights_raw)
            if not vr.valid:
                return _json_error(f"Invalid weights: {vr.error}", 400)
            weights = vr.normalized

            code_to_name = {}
            code_to_indicators = {}
            code_to_inst = {}

            def fetch(code: str) -> None:
                try:
                    history = get_stock_history_cached(code, days=days)
                    if history.empty:
                        return
                    quote = get_stock_quote_cached(code, max_age_seconds=60)
                    if quote:
                        code_to_name[code] = quote.name
                    snapshot = latest_indicator_snapshot(history)
                    if snapshot:
                        code_to_indicators[code] = {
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
                    inst = extract_institutional_signals(code, days=20)
                    if inst:
                        code_to_inst[code] = inst
                except Exception:
                    pass

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                list(executor.map(fetch, codes))

            results = score_batch(
                code_to_indicators=code_to_indicators,
                code_to_inst=code_to_inst,
                code_to_name=code_to_name,
                weights=weights,
            )

            return jsonify({
                "ok": True,
                "count": len(results),
                "weights_applied": weights,
                "results": [s.to_dict() for s in results],
            }), 200

        except Exception as exc:
            return _json_error(f"Custom scoring failed: {exc}", 500)

    @app.route("/api/score/<code>", methods=["GET"])
    def api_score_single(code: str) -> tuple[Any, int]:
        """Score a single stock with institutional multi-factor analysis."""
        try:
            from scorer import score_stock
            from async_data_fetcher import get_stock_history_cached, get_stock_quote_cached
            from indicators import latest_indicator_snapshot, calculate_indicators
            from institutional_tracker import extract_institutional_signals

            # Fetch data
            history = get_stock_history_cached(code, days=90)
            if history.empty:
                return _json_error(f"No historical data for {code}", 404)
            
            quote = get_stock_quote_cached(code, max_age_seconds=60)
            name = quote.name if quote else code

            # Compute indicators
            ind_df = calculate_indicators(history)
            snapshot = latest_indicator_snapshot(history)
            if snapshot is None:
                return _json_error("Failed to compute indicators", 500)
            
            indicators = {
                "close": snapshot.close,
                "change_percent": quote.change_percent if quote else None,
                "rsi14": snapshot.rsi14,
                "k": snapshot.k,
                "d": snapshot.d,
                "macd_dif": snapshot.macd_dif,
                "macd_dea": snapshot.macd_dea,
                "macd_hist": snapshot.macd_hist,
                "ma5": snapshot.ma5,
                "ma10": snapshot.ma10,
                "ma20": snapshot.ma20,
                "ma60": snapshot.ma60,
                "volume_ratio": snapshot.volume_ratio,
                "boll_upper": snapshot.boll_upper,
                "boll_middle": snapshot.boll_middle,
                "boll_lower": snapshot.boll_lower,
            }

            # Fetch turnover rate from history (computed as avg volume / current)
            turnover_from_vol = None
            if not history.empty and "volume" in history.columns:
                avg_vol = history["volume"].tail(20).mean()
                curr_vol = history["volume"].iloc[-1] if len(history) > 0 else 0
                if avg_vol and avg_vol > 0:
                    turnover_from_vol = (curr_vol / avg_vol - 1) * 100  # relative to avg
            indicators["turnover_rate"] = turnover_from_vol

            # Fetch institutional signals (may take a few seconds)
            inst = extract_institutional_signals(code, days=20)

            # Score
            result = score_stock(code=code, name=name, indicators=indicators, inst_signals=inst)
            return jsonify({"ok": True, **result.to_dict()}), 200

        except Exception as exc:
            return _json_error(f"Scoring failed: {exc}", 500)

    @app.route("/api/score/batch", methods=["POST"])
    def api_score_batch() -> tuple[Any, int]:
        """Batch score multiple stocks (max 50)."""
        try:
            import concurrent.futures
            from scorer import score_batch
            from async_data_fetcher import get_stock_history_cached, get_stock_quote_cached
            from indicators import latest_indicator_snapshot, calculate_indicators
            from institutional_tracker import extract_institutional_signals

            data = request.get_json() or {}
            codes = data.get("codes", [])
            if not codes:
                return _json_error("codes parameter is required", 400)
            if len(codes) > 50:
                return _json_error("Maximum 50 stocks per batch", 400)
            weights = data.get("weights", None)

            code_to_name = {}
            code_to_indicators = {}
            code_to_inst = {}

            def fetch_and_score(code: str) -> tuple[str, dict, dict]:
                try:
                    history = get_stock_history_cached(code, days=90)
                    if history.empty:
                        return code, {}, {}
                    quote = get_stock_quote_cached(code, max_age_seconds=60)
                    name = quote.name if quote else code
                    code_to_name[code] = name

                    ind_df = calculate_indicators(history)
                    snapshot = latest_indicator_snapshot(history)
                    if snapshot:
                        ind = {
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
                        code_to_indicators[code] = ind
                    inst = extract_institutional_signals(code, days=20)
                    if inst:
                        code_to_inst[code] = inst
                    return code, code_to_indicators.get(code, {}), {}
                except Exception:
                    return code, {}, {}

            # Parallel fetch (max 10 concurrent to avoid rate limiting)
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                futures = {executor.submit(fetch_and_score, c): c for c in codes}
                for future in concurrent.futures.as_completed(futures):
                    code, ind, _ = future.result()
                    if ind:
                        code_to_indicators[code] = ind

            results = score_batch(
                code_to_indicators=code_to_indicators,
                code_to_inst=code_to_inst,
                code_to_name=code_to_name,
                weights=weights,
            )
            return jsonify({
                "ok": True,
                "count": len(results),
                "results": [s.to_dict() for s in results],
            }), 200

        except Exception as exc:
            return _json_error(f"Batch scoring failed: {exc}", 500)

    @app.route("/api/score/top", methods=["GET"])
    def api_score_top() -> tuple[Any, int]:
        """Get top-N scored stocks from the market (uses pre-cached stock list)."""
        try:
            import concurrent.futures
            from scorer import score_batch
            from async_data_fetcher import get_stock_history_cached, get_stock_quote_cached
            from indicators import latest_indicator_snapshot, calculate_indicators
            from institutional_tracker import extract_institutional_signals

            top_n = int(request.args.get("top", 20))
            scan_limit = int(request.args.get("scan_limit", 100))
            if top_n > 50:
                return _json_error("Maximum top 50", 400)
            if scan_limit > 500:
                return _json_error("Maximum scan limit 500", 400)

            # Get stock list from DB
            from db_adapter import get_all_stocks
            stocks = get_all_stocks()[:scan_limit]

            code_to_name = {}
            code_to_indicators = {}
            code_to_inst = {}

            def process_stock(code: str) -> tuple[str, dict]:
                try:
                    history = get_stock_history_cached(code, days=90)
                    if history.empty or len(history) < 30:
                        return code, {}
                    quote = get_stock_quote_cached(code, max_age_seconds=60)
                    name = quote.name if quote else code
                    code_to_name[code] = name

                    ind_df = calculate_indicators(history)
                    snapshot = latest_indicator_snapshot(history)
                    if not snapshot:
                        return code, {}
                    ind = {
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
                    return code, ind
                except Exception:
                    return code, {}

            # Process stocks in parallel (faster for scanning)
            with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
                futures = {executor.submit(process_stock, s.code): s.code for s in stocks}
                for future in concurrent.futures.as_completed(futures):
                    code, ind = future.result()
                    if ind:
                        code_to_indicators[code] = ind

            results = score_batch(
                code_to_indicators=code_to_indicators,
                code_to_inst=code_to_inst,
                code_to_name=code_to_name,
            )
            # Return top N
            top = results[:top_n]
            return jsonify({
                "ok": True,
                "scanned": len(code_to_indicators),
                "top_n": top_n,
                "results": [s.to_dict() for s in top],
            }), 200

        except Exception as exc:
            return _json_error(f"Top-N scoring failed: {exc}", 500)

    # ---- ML Prediction API -------------------------------------------------

    @app.route("/api/ml/models", methods=["GET"])
    def api_ml_models() -> tuple[Any, int]:
        """List available ML model types."""
        try:
            from ml_predictor import get_available_models

            models = get_available_models()
            return jsonify({
                "ok": True,
                "count": len(models),
                "models": models,
            }), 200
        except Exception as exc:
            return _json_error(f"Failed to list models: {exc}", 500)

    @app.route("/api/ml/train", methods=["POST"])
    def api_ml_train() -> tuple[Any, int]:
        """Train an ML model for a specific stock."""
        try:
            from ml_predictor import train_model

            data = request.get_json() or {}
            code = data.get("code", "").strip()
            model_type = data.get("model_type", "logistic_regression")
            test_size = float(data.get("test_size", 0.2))

            if not code:
                return _json_error("stock code is required", 400)

            # Validate model type
            from ml_predictor import get_available_models
            valid_types = [m["type"] for m in get_available_models()]
            if model_type not in valid_types:
                return _json_error(
                    f"Invalid model_type. Available: {valid_types}", 400
                )

            # Fetch historical data (prefer DB, fallback to cache)
            history = get_stock_history(code, days=120, prefer_db=True)
            if history.empty:
                history = get_stock_history_cached(code, days=120)

            if history.empty or len(history) < 30:
                return _json_error(
                    f"Insufficient historical data for {code}. Need at least 30 days.", 404
                )

            # Train model
            result = train_model(
                stock_code=code,
                history_df=history,
                model_type=model_type,
                test_size=test_size,
            )

            if "error" in result:
                return _json_error(result["error"], 400)

            # Remove non-serializable objects from result
            serializable_result = {
                k: v for k, v in result.items()
                if k not in ("trained_model", "scaler")
            }

            return jsonify({
                "ok": True,
                "result": serializable_result,
            }), 200

        except Exception as exc:
            return _json_error(f"ML training failed: {exc}", 500)

    @app.route("/api/ml/predict", methods=["POST"])
    def api_ml_predict() -> tuple[Any, int]:
        """Get next-day direction prediction for a stock."""
        try:
            from ml_predictor import predict_next_day

            data = request.get_json() or {}
            code = data.get("code", "").strip()
            model_type = data.get("model_type", "logistic_regression")
            force_retrain = bool(data.get("force_retrain", False))

            if not code:
                return _json_error("stock code is required", 400)

            # Validate model type
            from ml_predictor import get_available_models
            valid_types = [m["type"] for m in get_available_models()]
            if model_type not in valid_types:
                return _json_error(
                    f"Invalid model_type. Available: {valid_types}", 400
                )

            # Fetch historical data
            history = get_stock_history(code, days=120, prefer_db=True)
            if history.empty:
                history = get_stock_history_cached(code, days=120)

            if history.empty or len(history) < 30:
                return _json_error(
                    f"Insufficient historical data for {code}. Need at least 30 days.", 404
                )

            # Get prediction
            result = predict_next_day(
                stock_code=code,
                history_df=history,
                model_type=model_type,
                force_retrain=force_retrain,
            )

            if "error" in result:
                return _json_error(result["error"], 400)

            return jsonify({
                "ok": True,
                "result": result,
            }), 200

        except Exception as exc:
            return _json_error(f"ML prediction failed: {exc}", 500)

    @app.route("/api/ml/backtest", methods=["GET"])
    def api_ml_backtest() -> tuple[Any, int]:
        """Backtest ML prediction accuracy over historical period."""
        try:
            from ml_predictor import backtest_prediction

            code = request.args.get("code", "").strip()
            model_type = request.args.get("model_type", "logistic_regression")
            days = int(request.args.get("days", "60"))

            if not code:
                return _json_error("stock code is required", 400)

            if days < 20 or days > 365:
                return _json_error("days must be between 20 and 365", 400)

            # Validate model type
            from ml_predictor import get_available_models
            valid_types = [m["type"] for m in get_available_models()]
            if model_type not in valid_types:
                return _json_error(
                    f"Invalid model_type. Available: {valid_types}", 400
                )

            # Fetch historical data
            history = get_stock_history(code, days=days + 30, prefer_db=True)
            if history.empty:
                history = get_stock_history_cached(code, days=days + 30)

            if history.empty or len(history) < 60:
                return _json_error(
                    f"Insufficient historical data for backtesting. Need at least 60 days.", 404
                )

            # Run backtest
            result = backtest_prediction(
                history_df=history,
                model_type=model_type,
                days=days,
            )

            if "error" in result:
                return _json_error(result["error"], 400)

            return jsonify({
                "ok": True,
                "result": result,
            }), 200

        except Exception as exc:
            return _json_error(f"ML backtest failed: {exc}", 500)

    @app.errorhandler(404)
    def not_found(error: Any) -> tuple[Any, int]:
        """Handle 404 errors."""
        return _json_error("Endpoint not found", 404)

    @app.errorhandler(500)
    def internal_error(error: Any) -> tuple[Any, int]:
        """Handle 500 errors."""
        return _json_error("Internal server error", 500)

    # Initialize SocketIO
    _init_socketio(app)

    return app


def _init_socketio(app: Flask) -> None:
    """Initialize SocketIO with the Flask app."""
    global socketio

    # Configure async mode based on environment
    async_mode = "eventlet" if os.environ.get("USE_EVENTLET") else "threading"

    socketio = SocketIO(
        app,
        async_mode=async_mode,
        cors_allowed_origins="*",
        ping_timeout=60,
        ping_interval=25,
    )

    # Client subscriptions tracking
    client_subscriptions: dict[str, set[str]] = {}

    @socketio.on("connect")
    def handle_connect() -> None:
        """Handle client connection."""
        client_id = request.sid
        client_subscriptions[client_id] = set()
        emit("connected", {"status": "ok", "client_id": client_id})

    @socketio.on("disconnect")
    def handle_disconnect() -> None:
        """Handle client disconnection."""
        client_id = request.sid
        if client_id in client_subscriptions:
            # Unsubscribe all stocks for this client
            codes = client_subscriptions[client_id]
            if codes:
                publisher = get_data_publisher()
                for code in codes:
                    publisher.unsubscribe([code])
            del client_subscriptions[client_id]

    @socketio.on("subscribe")
    def handle_subscribe(data: dict) -> None:
        """Subscribe to stock codes for real-time updates.

        Expected data: {"codes": ["000001", "000002", ...]}
        """
        client_id = request.sid
        codes = data.get("codes", [])

        if not isinstance(codes, list):
            emit("error", {"message": "codes must be a list"})
            return

        # Normalize codes
        codes = [c.strip() for c in codes if isinstance(c, str)]

        # Update client subscriptions
        if client_id not in client_subscriptions:
            client_subscriptions[client_id] = set()
        client_subscriptions[client_id].update(codes)

        # Subscribe to data publisher
        publisher = get_data_publisher()
        publisher.subscribe(codes)

        emit("subscribed", {"codes": list(client_subscriptions[client_id])})

    @socketio.on("unsubscribe")
    def handle_unsubscribe(data: dict) -> None:
        """Unsubscribe from stock codes.

        Expected data: {"codes": ["000001", "000002", ...]}
        """
        client_id = request.sid
        codes = data.get("codes", [])

        if not isinstance(codes, list):
            emit("error", {"message": "codes must be a list"})
            return

        # Update client subscriptions
        if client_id in client_subscriptions:
            client_subscriptions[client_id].difference_update(codes)

        # Unsubscribe from data publisher
        publisher = get_data_publisher()
        publisher.unsubscribe(codes)

        emit("unsubscribed", {"codes": codes})

    @socketio.on("get_quote")
    def handle_get_quote(data: dict) -> None:
        """Get real-time quote for specific stocks (one-shot).

        Expected data: {"codes": ["000001", "000002", ...]}
        """
        codes = data.get("codes", [])

        if not isinstance(codes, list):
            emit("error", {"message": "codes must be a list"})
            return

        quotes = []
        for code in codes:
            try:
                quote = get_stock_quote(str(code), max_age_seconds=5)
                if quote:
                    quotes.append({
                        "code": quote.code,
                        "name": quote.name,
                        "price": quote.last_price,
                        "change": quote.change,
                        "change_percent": quote.change_percent,
                        "volume": quote.volume,
                        "amount": quote.amount,
                        "high": quote.high_price,
                        "low": quote.low_price,
                        "open": quote.open_price,
                        "prev_close": quote.prev_close,
                        "market_value": quote.total_market_value,
                        "timestamp": quote.timestamp,
                    })
            except Exception as exc:
                quotes.append({"code": code, "error": str(exc)})

        emit("quote_response", {"quotes": quotes})

    # Set up data publisher callback for broadcasting
    def broadcast_data(event_type: str, data: dict) -> None:
        """Broadcast data to all connected clients."""
        if socketio:
            socketio.emit(event_type, data, broadcast=True)

    publisher = get_data_publisher()
    publisher.add_callback(broadcast_data)
    publisher.start()


def _json_error(message: str, status_code: int = 400) -> tuple[Any, int]:
    """Create a JSON error response."""
    response = jsonify({"error": message, "status": "error"})
    return response, status_code


def _parse_bool(value: str) -> bool:
    """Parse a string as boolean."""
    return value.lower() in ("true", "1", "yes", "on")


if __name__ == "__main__":
    flask_app = create_app()
    flask_app.run(host="0.0.0.0", port=5001, debug=True)