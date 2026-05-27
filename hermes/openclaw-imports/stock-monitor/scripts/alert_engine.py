"""Alert evaluation engine: checks rules against live stock data and triggers notifications."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from alert_models import (
    AlertDirection,
    AlertFired,
    AlertOperator,
    AlertRule,
    AlertSignal,
)


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------

_ALERT_RULES_FILE = Path(__file__).resolve().parent.parent / ".alert_rules.json"
_ALERT_HISTORY_FILE = Path(__file__).resolve().parent.parent / ".alert_history.json"
_LOCK = threading.Lock()

# In-memory cache (loaded lazily)
_rules_cache: dict[str, AlertRule] = {}
_history_cache: list[AlertFired] = []


def _load_rules() -> dict[str, AlertRule]:
    """Load rules from disk, return in-memory dict keyed by id."""
    global _rules_cache
    if _rules_cache:
        return _rules_cache
    if not _ALERT_RULES_FILE.exists():
        _rules_cache = {}
        return _rules_cache
    try:
        with _ALERT_RULES_FILE.open() as f:
            raw = json.load(f)
        _rules_cache = {r["id"]: AlertRule.from_dict(r) for r in raw}
    except Exception:
        _rules_cache = {}
    return _rules_cache


def _save_rules(rules: dict[str, AlertRule]) -> None:
    """Persist rules to disk."""
    global _rules_cache
    _rules_cache = rules
    with _ALERT_RULES_FILE.open("w") as f:
        json.dump([r.to_dict() for r in rules.values()], f, ensure_ascii=False, indent=2)


def _load_history() -> list[AlertFired]:
    """Load fired alert history."""
    global _history_cache
    if _history_cache:
        return _history_cache
    if not _ALERT_HISTORY_FILE.exists():
        _history_cache = []
        return _history_cache
    try:
        with _ALERT_HISTORY_FILE.open() as f:
            raw = json.load(f)
        _history_cache = [
            AlertFired(
                id=h.get("id", ""),
                rule_id=h.get("rule_id", ""),
                code=h.get("code", ""),
                name=h.get("name", ""),
                signal=h.get("signal", ""),
                message=h.get("message", ""),
                triggered_at=h.get("triggered_at", ""),
                snapshot=h.get("snapshot", {}),
            )
            for h in raw
        ]
    except Exception:
        _history_cache = []
    return _history_cache


def _save_history(history: list[AlertFired]) -> None:
    """Persist history to disk (keep last 200 records)."""
    global _history_cache
    # Keep last 200 fired alerts
    trimmed = history[-200:]
    _history_cache = trimmed
    with _ALERT_HISTORY_FILE.open("w") as f:
        json.dump([h.to_dict() for h in trimmed], f, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------------------
# Signal value extraction
# ---------------------------------------------------------------------------

def get_signal_value(
    signal: AlertSignal,
    current: dict[str, Any],
    history_df: pd.DataFrame,
) -> Optional[float]:
    """Extract the numeric value of a signal from current indicator data.
    
    Args:
        signal: The signal type to extract
        current: Current indicator snapshot dict (from analyzer result or IndicatorSnapshot as dict)
        history_df: Historical K-line data (recent rows, used for cross detection)
        
    Returns:
        The signal's numeric value, or None if unavailable
    """
    import numpy as np

    def _v(key: str) -> Optional[float]:
        """Safely get float from current snapshot dict."""
        val = current.get(key)
        if val is None:
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    def _last_n(n: int, col: str) -> Optional[pd.Series]:
        """Get last n values of a column as Series (newest last), or None."""
        if history_df is None or history_df.empty or len(history_df) < n:
            return None
        if col not in history_df.columns:
            return None
        return history_df[col].tail(n).reset_index(drop=True)

    def _cross_up(series: pd.Series, threshold: float) -> bool:
        """Detect if series just crossed above threshold (last value > threshold, prev <= threshold)."""
        if series is None or len(series) < 2:
            return False
        prev, curr = float(series.iloc[-2]), float(series.iloc[-1])
        return (prev <= threshold) and (curr > threshold)

    def _cross_down(series: pd.Series, threshold: float) -> bool:
        if series is None or len(series) < 2:
            return False
        prev, curr = float(series.iloc[-2]), float(series.iloc[-1])
        return (prev >= threshold) and (curr < threshold)

    price = _v("close")
    ma5 = _v("ma5")
    ma10 = _v("ma10")
    ma20 = _v("ma20")
    ma60 = _v("ma60")
    rsi = _v("rsi14")
    k = _v("k")
    d = _v("d")
    dif = _v("macd_dif")
    dea = _v("macd_dea")
    hist = _v("macd_hist")
    vol_ratio = _v("volume_ratio")
    boll_upper = _v("boll_upper")
    boll_middle = _v("boll_middle")
    boll_lower = _v("boll_lower")
    change_pct = _v("change_percent")

    if history_df is not None and not history_df.empty:
        close_series = history_df["close"].tail(5).reset_index(drop=True)
        ma5_series = history_df["MA5"].tail(5).reset_index(drop=True) if "MA5" in history_df.columns else None
        ma10_series = history_df["MA10"].tail(5).reset_index(drop=True) if "MA10" in history_df.columns else None
        ma20_series = history_df["MA20"].tail(5).reset_index(drop=True) if "MA20" in history_df.columns else None
        k_series = history_df["K"].tail(5).reset_index(drop=True) if "K" in history_df.columns else None
        d_series = history_df["D"].tail(5).reset_index(drop=True) if "D" in history_df.columns else None
        dif_series = history_df["MACD_DIF"].tail(5).reset_index(drop=True) if "MACD_DIF" in history_df.columns else None
        dea_series = history_df["MACD_DEA"].tail(5).reset_index(drop=True) if "MACD_DEA" in history_df.columns else None
        rsi_series = history_df["RSI14"].tail(5).reset_index(drop=True) if "RSI14" in history_df.columns else None
    else:
        close_series = ma5_series = ma10_series = ma20_series = None
        k_series = d_series = dif_series = dea_series = rsi_series = None

    sig = AlertSignal(signal)
    
    # Price-based
    if sig == AlertSignal.PRICE:
        return price
    if sig == AlertSignal.CHANGE_PCT:
        return change_pct if change_pct is not None else _v("change_percent")
    
    # MA comparisons
    if sig == AlertSignal.PRICE_VS_MA5:
        if price is None or ma5 is None: return None
        return price - ma5
    if sig == AlertSignal.PRICE_VS_MA10:
        if price is None or ma10 is None: return None
        return price - ma10
    if sig == AlertSignal.PRICE_VS_MA20:
        if price is None or ma20 is None: return None
        return price - ma20
    if sig == AlertSignal.PRICE_VS_MA60:
        if price is None or ma60 is None: return None
        return price - ma60
    
    # MA crosses
    if sig == AlertSignal.MA5_VS_MA10:
        if ma5 is None or ma10 is None: return None
        return ma5 - ma10
    if sig == AlertSignal.MA5_VS_MA20:
        if ma5 is None or ma20 is None: return None
        return ma5 - ma20
    if sig == AlertSignal.MA10_VS_MA20:
        if ma10 is None or ma20 is None: return None
        return ma10 - ma20
    
    # RSI
    if sig == AlertSignal.RSI:
        return rsi
    if sig == AlertSignal.RSI_OVERSOLD:
        return rsi  # numeric check happens in _evaluate_condition
    if sig == AlertSignal.RSI_OVERBOUGHT:
        return rsi
    if sig == AlertSignal.RSI_CROSS_50:
        return rsi  # cross check happens in _evaluate_condition
    
    # KDJ
    if sig == AlertSignal.KDJ_GOLDEN_CROSS:
        if k_series is not None and d_series is not None and len(k_series) >= 2:
            prev_k, curr_k = k_series.iloc[-2], k_series.iloc[-1]
            prev_d, curr_d = d_series.iloc[-2], d_series.iloc[-1]
            return 1.0 if (prev_k <= prev_d and curr_k > curr_d) else 0.0
        return None
    if sig == AlertSignal.KDJ_DEAD_CROSS:
        if k_series is not None and d_series is not None and len(k_series) >= 2:
            prev_k, curr_k = k_series.iloc[-2], k_series.iloc[-1]
            prev_d, curr_d = d_series.iloc[-2], d_series.iloc[-1]
            return 1.0 if (prev_k >= prev_d and curr_k < curr_d) else 0.0
        return None
    if sig == AlertSignal.KDJ_OVERSOLD:
        return k
    if sig == AlertSignal.KDJ_OVERBOUGHT:
        return k
    
    # MACD
    if sig == AlertSignal.MACD_DIF:
        return dif
    if sig == AlertSignal.MACD_DEA:
        return dea
    if sig == AlertSignal.MACD_HIST:
        return hist
    if sig == AlertSignal.MACD_GOLDEN_CROSS:
        if dif_series is not None and dea_series is not None and len(dif_series) >= 2:
            prev_d, curr_d = dif_series.iloc[-2], dif_series.iloc[-1]
            prev_dea, curr_dea = dea_series.iloc[-2], dea_series.iloc[-1]
            return 1.0 if (prev_d <= prev_dea and curr_d > curr_dea) else 0.0
        return None
    if sig == AlertSignal.MACD_DEAD_CROSS:
        if dif_series is not None and dea_series is not None and len(dif_series) >= 2:
            prev_d, curr_d = dif_series.iloc[-2], dif_series.iloc[-1]
            prev_dea, curr_dea = dea_series.iloc[-2], dea_series.iloc[-1]
            return 1.0 if (prev_d >= prev_dea and curr_d < curr_dea) else 0.0
        return None
    
    # BOLL
    if sig == AlertSignal.PRICE_VS_BOLL_UPPER:
        if price is None or boll_upper is None: return None
        return price - boll_upper
    if sig == AlertSignal.PRICE_VS_BOLL_LOWER:
        if price is None or boll_lower is None: return None
        return price - boll_lower
    if sig == AlertSignal.PRICE_VS_BOLL_MIDDLE:
        if price is None or boll_middle is None: return None
        return price - boll_middle
    if sig == AlertSignal.BOLL_BREAK_UP:
        if boll_upper is None or price is None: return None
        # Cross above upper band in last bar
        if history_df is not None and len(history_df) >= 2:
            prev_close = float(history_df["close"].iloc[-2])
            curr_close = float(history_df["close"].iloc[-1])
            prev_boll = float(history_df["BOLL_UPPER"].iloc[-2]) if "BOLL_UPPER" in history_df.columns else None
            curr_boll = float(boll_upper)
            if prev_boll is not None:
                return 1.0 if (prev_close <= prev_boll and curr_close > curr_boll) else 0.0
        return None
    if sig == AlertSignal.BOLL_BREAK_DOWN:
        if boll_lower is None or price is None: return None
        if history_df is not None and len(history_df) >= 2:
            prev_close = float(history_df["close"].iloc[-2])
            curr_close = float(history_df["close"].iloc[-1])
            prev_boll = float(history_df["BOLL_LOWER"].iloc[-2]) if "BOLL_LOWER" in history_df.columns else None
            curr_boll = float(boll_lower)
            if prev_boll is not None:
                return 1.0 if (prev_close >= prev_boll and curr_close < curr_boll) else 0.0
        return None
    
    # Volume
    if sig == AlertSignal.VOLUME_RATIO:
        return vol_ratio
    if sig == AlertSignal.VOLUME_SPIKE:
        return vol_ratio
    
    return None


def _evaluate_condition(
    rule: AlertRule,
    value: Optional[float],
) -> bool:
    """Evaluate if a rule's condition is satisfied by the current value.
    
    Args:
        rule: The alert rule
        value: Current signal value (may be None)
        
    Returns:
        True if condition is met, False otherwise
    """
    if value is None:
        return False
    
    op = AlertOperator(rule.operator)
    sig = AlertSignal(rule.signal)
    thresh = rule.threshold
    
    # Handle cross signals (these return 0.0/1.0 from get_signal_value)
    if op in (AlertOperator.CROSS_UP, AlertOperator.CROSS_DOWN):
        if sig in (AlertSignal.MACD_GOLDEN_CROSS, AlertSignal.MACD_DEAD_CROSS,
                   AlertSignal.KDJ_GOLDEN_CROSS, AlertSignal.KDJ_DEAD_CROSS,
                   AlertSignal.BOLL_BREAK_UP, AlertSignal.BOLL_BREAK_DOWN):
            return bool(value >= 1.0)
    
    # Shortcut signals: RSI_OVERSOLD = RSI < 30, RSI_OVERBOUGHT = RSI > 70
    if sig == AlertSignal.RSI_OVERSOLD:
        return value < thresh
    if sig == AlertSignal.RSI_OVERBOUGHT:
        return value > thresh
    if sig == AlertSignal.KDJ_OVERSOLD:
        return value < thresh
    if sig == AlertSignal.KDJ_OVERBOUGHT:
        return value > thresh
    
    # Direction filter
    if rule.direction == AlertDirection.UP and value <= thresh:
        return False
    if rule.direction == AlertDirection.DOWN and value >= thresh:
        return False
    
    # Standard numeric comparison
    if op == AlertOperator.GT:
        return value > thresh
    if op == AlertOperator.LT:
        return value < thresh
    if op == AlertOperator.GTE:
        return value >= thresh
    if op == AlertOperator.LTE:
        return value <= thresh
    
    return False


# ---------------------------------------------------------------------------
# Alert engine
# ---------------------------------------------------------------------------

class AlertEngine:
    """In-memory alert engine for evaluating rules against live stock data."""

    def __init__(self) -> None:
        self._lock = _LOCK

    # ---- CRUD -----------------------------------------------------------

    def add_rule(self, rule: AlertRule) -> AlertRule:
        with self._lock:
            rules = _load_rules()
            rules[rule.id] = rule
            _save_rules(rules)
            return rule

    def get_rule(self, rule_id: str) -> Optional[AlertRule]:
        with self._lock:
            return _load_rules().get(rule_id)

    def list_rules(self) -> list[AlertRule]:
        with self._lock:
            return list(_load_rules().values())

    def update_rule(self, rule_id: str, updates: dict[str, Any]) -> Optional[AlertRule]:
        with self._lock:
            rules = _load_rules()
            rule = rules.get(rule_id)
            if rule is None:
                return None
            for key, val in updates.items():
                if key in ("signal",):
                    setattr(rule, key, AlertSignal(val))
                elif key in ("operator",):
                    setattr(rule, key, AlertOperator(val))
                elif key in ("direction",):
                    setattr(rule, key, AlertDirection(val))
                elif key in ("enabled",):
                    setattr(rule, key, bool(val))
                elif key in ("threshold", "cooldown_minutes"):
                    setattr(rule, key, float(val) if key == "threshold" else int(val))
                elif key in ("code", "name"):
                    setattr(rule, key, str(val))
            rules[rule_id] = rule
            _save_rules(rules)
            return rule

    def delete_rule(self, rule_id: str) -> bool:
        with self._lock:
            rules = _load_rules()
            if rule_id in rules:
                del rules[rule_id]
                _save_rules(rules)
                return True
            return False

    def clear_all_rules(self) -> int:
        with self._lock:
            count = len(_load_rules())
            _save_rules({})
            return count

    # ---- Evaluation ----------------------------------------------------

    def evaluate_rule(
        self,
        rule: AlertRule,
        current_snapshot: dict[str, Any],
        history_df: pd.DataFrame,
    ) -> tuple[bool, Optional[AlertFired]]:
        """Evaluate a single rule against current data.
        
        Returns:
            (triggered: bool, alert: AlertFired or None)
        """
        if not rule.enabled:
            return False, None

        # Cooldown check
        if rule.last_triggered:
            try:
                last = datetime.fromisoformat(rule.last_triggered)
                cooldown = timedelta(minutes=rule.cooldown_minutes)
                if datetime.now() - last < cooldown:
                    return False, None
            except ValueError:
                pass

        # Get signal value
        value = get_signal_value(rule.signal, current_snapshot, history_df)
        
        # Evaluate condition
        triggered = _evaluate_condition(rule, value)
        
        if not triggered:
            return False, None

        # Build alert message
        signal_label = rule.signal.value
        op_label = rule.operator.value
        thresh = rule.threshold
        name = rule.name or rule.code
        
        if rule.signal in (
            AlertSignal.MACD_GOLDEN_CROSS, AlertSignal.MACD_DEAD_CROSS,
            AlertSignal.KDJ_GOLDEN_CROSS, AlertSignal.KDJ_DEAD_CROSS,
            AlertSignal.BOLL_BREAK_UP, AlertSignal.BOLL_BREAK_DOWN,
        ):
            direction_word = "出现" if value else "消失"
            msg = f"【{name}】{signal_label.replace('_', ' ')}信号{direction_word}，当前值={value:.2f}"
        else:
            msg = (f"【{name} {rule.code}】{signal_label}={value:.2f} "
                   f"({op_label} {thresh}) 触发预警")

        alert = AlertFired(
            rule_id=rule.id,
            code=rule.code,
            name=name,
            signal=signal_label,
            message=msg,
            snapshot={
                "value": value,
                "threshold": thresh,
                "operator": op_label,
                **{k: v for k, v in current_snapshot.items() if v is not None and k in (
                    "close", "change_percent", "rsi14", "k", "d",
                    "macd_dif", "macd_dea", "macd_hist",
                    "ma5", "ma10", "ma20", "ma60",
                    "volume_ratio",
                )},
            },
        )
        return True, alert

    def evaluate_all_rules(
        self,
        code_to_snapshot: dict[str, dict[str, Any]],
        code_to_history: dict[str, pd.DataFrame],
    ) -> list[AlertFired]:
        """Evaluate all enabled rules against provided stock data.
        
        Args:
            code_to_snapshot: dict mapping stock code -> indicator snapshot dict
            code_to_history: dict mapping stock code -> historical DataFrame
            
        Returns:
            List of AlertFired objects for all triggered alerts
        """
        fired: list[AlertFired] = []
        with self._lock:
            rules = list(_load_rules().values())
        
        for rule in rules:
            if not rule.enabled:
                continue
            snapshot = code_to_snapshot.get(rule.code)
            if snapshot is None:
                continue
            history = code_to_history.get(rule.code, pd.DataFrame())
            
            triggered, alert = self.evaluate_rule(rule, snapshot, history)
            if triggered and alert:
                # Update last_triggered timestamp
                rule.last_triggered = datetime.now().isoformat()
                with self._lock:
                    rules_dict = _load_rules()
                    rules_dict[rule.id] = rule
                    _save_rules(rules_dict)
                
                fired.append(alert)
        
        return fired

    # ---- History -------------------------------------------------------

    def get_history(self, limit: int = 50) -> list[AlertFired]:
        """Get recent fired alerts."""
        with self._lock:
            history = _load_history()
            return list(reversed(history[-limit:]))

    def add_to_history(self, alert: AlertFired) -> None:
        with self._lock:
            history = _load_history()
            history.append(alert)
            _save_history(history)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_engine: Optional[AlertEngine] = None


def get_alert_engine() -> AlertEngine:
    global _engine
    if _engine is None:
        _engine = AlertEngine()
    return _engine
