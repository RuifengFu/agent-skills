"""Signal analysis and screening engine for A-share stocks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Optional

import pandas as pd

from indicators import calculate_indicators, latest_indicator_snapshot


@dataclass
class Signal:
    """One analysis signal from indicator logic."""

    category: str
    action: str
    description: str
    score: int


@dataclass
class ScreenFilters:
    """Filter switches for stock screening."""

    golden_cross: bool = False
    death_cross: bool = False
    oversold: bool = False
    overbought: bool = False
    volume_spike: bool = False
    breakout: bool = False
    breakdown: bool = False
    volume_ratio_threshold: float = 1.5


@dataclass
class AnalysisResult:
    """Final stock analysis output for API responses."""

    code: str
    name: Optional[str]
    recommendation: str
    score: int
    latest_close: Optional[float]
    generated_at: str
    signals: list[Signal]
    indicators: dict[str, Optional[float]]


def _cross_up(series_a: pd.Series, series_b: pd.Series) -> bool:
    """Check if series_a crosses above series_b on the latest bar."""
    if len(series_a) < 2 or len(series_b) < 2:
        return False
    prev_a = series_a.iloc[-2]
    prev_b = series_b.iloc[-2]
    curr_a = series_a.iloc[-1]
    curr_b = series_b.iloc[-1]
    if pd.isna(prev_a) or pd.isna(prev_b) or pd.isna(curr_a) or pd.isna(curr_b):
        return False
    return prev_a <= prev_b and curr_a > curr_b


def _cross_down(series_a: pd.Series, series_b: pd.Series) -> bool:
    """Check if series_a crosses below series_b on the latest bar."""
    if len(series_a) < 2 or len(series_b) < 2:
        return False
    prev_a = series_a.iloc[-2]
    prev_b = series_b.iloc[-2]
    curr_a = series_a.iloc[-1]
    curr_b = series_b.iloc[-1]
    if pd.isna(prev_a) or pd.isna(prev_b) or pd.isna(curr_a) or pd.isna(curr_b):
        return False
    return prev_a >= prev_b and curr_a < curr_b


def _to_float(value: object) -> Optional[float]:
    """Convert a value to Optional[float] safely."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(numeric):
        return None
    return numeric


def analyze_stock(code: str, history_df: pd.DataFrame, name: Optional[str] = None) -> AnalysisResult:
    """Analyze one stock based on computed technical indicators."""
    indicator_df = calculate_indicators(history_df)

    if indicator_df.empty:
        return AnalysisResult(
            code=code,
            name=name,
            recommendation="insufficient_data",
            score=0,
            latest_close=None,
            generated_at=datetime.now().isoformat(timespec="seconds"),
            signals=[
                Signal(
                    category="data",
                    action="watch",
                    description="No historical data available for analysis.",
                    score=0,
                )
            ],
            indicators={},
        )

    signals: list[Signal] = []
    total_score = 0

    ma5 = indicator_df["MA5"]
    ma10 = indicator_df["MA10"]

    if _cross_up(ma5, ma10):
        signals.append(
            Signal(
                category="trend",
                action="buy",
                description="Golden cross detected: MA5 crossed above MA10.",
                score=2,
            )
        )
        total_score += 2

    if _cross_down(ma5, ma10):
        signals.append(
            Signal(
                category="trend",
                action="sell",
                description="Death cross detected: MA5 crossed below MA10.",
                score=-2,
            )
        )
        total_score -= 2

    macd_hist = indicator_df["MACD_HIST"]
    zero_line = pd.Series([0.0] * len(macd_hist))
    if _cross_up(macd_hist, zero_line):
        signals.append(
            Signal(
                category="momentum",
                action="buy",
                description="MACD histogram crossed above zero.",
                score=1,
            )
        )
        total_score += 1

    if _cross_down(macd_hist, zero_line):
        signals.append(
            Signal(
                category="momentum",
                action="sell",
                description="MACD histogram crossed below zero.",
                score=-1,
            )
        )
        total_score -= 1

    latest = indicator_df.iloc[-1]
    rsi14 = _to_float(latest.get("RSI14"))
    if rsi14 is not None and rsi14 < 30:
        signals.append(
            Signal(
                category="oscillator",
                action="buy",
                description=f"RSI14={rsi14:.2f}, oversold zone.",
                score=1,
            )
        )
        total_score += 1

    if rsi14 is not None and rsi14 > 70:
        signals.append(
            Signal(
                category="oscillator",
                action="sell",
                description=f"RSI14={rsi14:.2f}, overbought zone.",
                score=-1,
            )
        )
        total_score -= 1

    j_value = _to_float(latest.get("J"))
    if j_value is not None and j_value < 0:
        signals.append(
            Signal(
                category="oscillator",
                action="buy",
                description=f"KDJ J={j_value:.2f}, deep oversold pressure.",
                score=1,
            )
        )
        total_score += 1

    if j_value is not None and j_value > 100:
        signals.append(
            Signal(
                category="oscillator",
                action="sell",
                description=f"KDJ J={j_value:.2f}, short-term overbought.",
                score=-1,
            )
        )
        total_score -= 1

    volume_ratio = _to_float(latest.get("VOLUME_RATIO"))
    price_change_pct = _to_float(latest.get("PRICE_CHANGE_PCT"))
    if volume_ratio is not None and price_change_pct is not None:
        if volume_ratio >= 1.8 and price_change_pct > 1.0:
            signals.append(
                Signal(
                    category="volume_price",
                    action="buy",
                    description=(
                        f"Volume-price expansion: ratio={volume_ratio:.2f}, "
                        f"change={price_change_pct:.2f}%."
                    ),
                    score=1,
                )
            )
            total_score += 1
        elif volume_ratio >= 1.8 and price_change_pct < -1.0:
            signals.append(
                Signal(
                    category="volume_price",
                    action="sell",
                    description=(
                        f"Heavy volume decline: ratio={volume_ratio:.2f}, "
                        f"change={price_change_pct:.2f}%."
                    ),
                    score=-1,
                )
            )
            total_score -= 1

    rolling_high = indicator_df["high"].rolling(window=20, min_periods=20).max().shift(1)
    rolling_low = indicator_df["low"].rolling(window=20, min_periods=20).min().shift(1)
    latest_close = _to_float(latest.get("close"))
    prev_high = _to_float(rolling_high.iloc[-1]) if len(rolling_high) else None
    prev_low = _to_float(rolling_low.iloc[-1]) if len(rolling_low) else None

    if latest_close is not None and prev_high is not None and latest_close > prev_high:
        signals.append(
            Signal(
                category="breakout",
                action="buy",
                description="Price broke above previous 20-day high.",
                score=2,
            )
        )
        total_score += 2

    if latest_close is not None and prev_low is not None and latest_close < prev_low:
        signals.append(
            Signal(
                category="breakout",
                action="sell",
                description="Price fell below previous 20-day low.",
                score=-2,
            )
        )
        total_score -= 2

    if total_score >= 3:
        recommendation = "strong_buy"
    elif total_score >= 1:
        recommendation = "buy"
    elif total_score <= -3:
        recommendation = "strong_sell"
    elif total_score <= -1:
        recommendation = "sell"
    else:
        recommendation = "hold"

    if not signals:
        signals.append(
            Signal(
                category="baseline",
                action="watch",
                description="No strong technical signal detected.",
                score=0,
            )
        )

    snapshot = latest_indicator_snapshot(history_df)
    indicators = asdict(snapshot) if snapshot is not None else {}

    return AnalysisResult(
        code=code,
        name=name,
        recommendation=recommendation,
        score=total_score,
        latest_close=latest_close,
        generated_at=datetime.now().isoformat(timespec="seconds"),
        signals=signals,
        indicators=indicators,
    )


def screen_stock(history_df: pd.DataFrame, filters: ScreenFilters) -> bool:
    """Check if one stock matches all enabled screening filters."""
    indicator_df = calculate_indicators(history_df)
    if indicator_df.empty or len(indicator_df) < 2:
        return False

    latest = indicator_df.iloc[-1]

    if filters.golden_cross and not _cross_up(indicator_df["MA5"], indicator_df["MA10"]):
        return False

    if filters.death_cross and not _cross_down(indicator_df["MA5"], indicator_df["MA10"]):
        return False

    rsi14 = _to_float(latest.get("RSI14"))
    if filters.oversold and (rsi14 is None or rsi14 >= 30):
        return False

    if filters.overbought and (rsi14 is None or rsi14 <= 70):
        return False

    volume_ratio = _to_float(latest.get("VOLUME_RATIO"))
    if filters.volume_spike and (
        volume_ratio is None or volume_ratio < filters.volume_ratio_threshold
    ):
        return False

    latest_close = _to_float(latest.get("close"))
    rolling_high = indicator_df["high"].rolling(window=20, min_periods=20).max().shift(1)
    rolling_low = indicator_df["low"].rolling(window=20, min_periods=20).min().shift(1)

    previous_high = _to_float(rolling_high.iloc[-1]) if len(rolling_high) else None
    previous_low = _to_float(rolling_low.iloc[-1]) if len(rolling_low) else None

    if filters.breakout and (
        latest_close is None or previous_high is None or latest_close <= previous_high
    ):
        return False

    if filters.breakdown and (
        latest_close is None or previous_low is None or latest_close >= previous_low
    ):
        return False

    return True
