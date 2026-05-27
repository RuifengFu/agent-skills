"""Technical indicator calculations for stock analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import pandas as pd


@dataclass
class IndicatorSnapshot:
    """Latest technical indicator values for one stock."""

    close: Optional[float]
    ma5: Optional[float]
    ma10: Optional[float]
    ma20: Optional[float]
    ma60: Optional[float]
    macd_dif: Optional[float]
    macd_dea: Optional[float]
    macd_hist: Optional[float]
    rsi14: Optional[float]
    k: Optional[float]
    d: Optional[float]
    j: Optional[float]
    boll_upper: Optional[float]
    boll_middle: Optional[float]
    boll_lower: Optional[float]
    vol_ma5: Optional[float]
    vol_ma10: Optional[float]
    volume_ratio: Optional[float]


def _opt_float(value: object) -> Optional[float]:
    """Convert a value to Optional[float], preserving missing values."""
    if value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(numeric):
        return None
    return numeric


def calculate_indicators(history_df: pd.DataFrame) -> pd.DataFrame:
    """Calculate common technical indicators on top of historical K-line data."""
    if history_df.empty:
        return history_df.copy()

    df = history_df.copy()
    if "date" in df.columns:
        df = df.sort_values("date").reset_index(drop=True)

    for column in ("open", "close", "high", "low", "volume"):
        if column not in df.columns:
            df[column] = pd.NA
        df[column] = pd.to_numeric(df[column], errors="coerce")

    # Moving averages
    df["MA5"] = df["close"].rolling(window=5, min_periods=1).mean()
    df["MA10"] = df["close"].rolling(window=10, min_periods=1).mean()
    df["MA20"] = df["close"].rolling(window=20, min_periods=1).mean()
    df["MA60"] = df["close"].rolling(window=60, min_periods=1).mean()

    # MACD (12, 26, 9)
    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()
    df["MACD_DIF"] = ema12 - ema26
    df["MACD_DEA"] = df["MACD_DIF"].ewm(span=9, adjust=False).mean()
    df["MACD_HIST"] = (df["MACD_DIF"] - df["MACD_DEA"]) * 2

    # RSI (14)
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    df["RSI14"] = 100 - (100 / (1 + rs))

    # KDJ (9, 3, 3)
    low_n = df["low"].rolling(window=9, min_periods=1).min()
    high_n = df["high"].rolling(window=9, min_periods=1).max()
    rsv = ((df["close"] - low_n) / (high_n - low_n).replace(0, pd.NA) * 100).fillna(50)
    df["K"] = rsv.ewm(com=2, adjust=False).mean()
    df["D"] = df["K"].ewm(com=2, adjust=False).mean()
    df["J"] = 3 * df["K"] - 2 * df["D"]

    # BOLL (20, 2)
    df["BOLL_MIDDLE"] = df["close"].rolling(window=20, min_periods=20).mean()
    rolling_std = df["close"].rolling(window=20, min_periods=20).std(ddof=0)
    df["BOLL_UPPER"] = df["BOLL_MIDDLE"] + 2 * rolling_std
    df["BOLL_LOWER"] = df["BOLL_MIDDLE"] - 2 * rolling_std

    # Volume indicators
    df["VOL_MA5"] = df["volume"].rolling(window=5, min_periods=1).mean()
    df["VOL_MA10"] = df["volume"].rolling(window=10, min_periods=1).mean()
    df["VOLUME_RATIO"] = df["volume"] / df["VOL_MA5"].replace(0, pd.NA)
    df["PRICE_CHANGE_PCT"] = df["close"].pct_change() * 100

    return df


def latest_indicator_snapshot(history_df: pd.DataFrame) -> Optional[IndicatorSnapshot]:
    """Return latest indicator snapshot from historical data."""
    indicator_df = calculate_indicators(history_df)
    if indicator_df.empty:
        return None

    row = indicator_df.iloc[-1]
    return IndicatorSnapshot(
        close=_opt_float(row.get("close")),
        ma5=_opt_float(row.get("MA5")),
        ma10=_opt_float(row.get("MA10")),
        ma20=_opt_float(row.get("MA20")),
        ma60=_opt_float(row.get("MA60")),
        macd_dif=_opt_float(row.get("MACD_DIF")),
        macd_dea=_opt_float(row.get("MACD_DEA")),
        macd_hist=_opt_float(row.get("MACD_HIST")),
        rsi14=_opt_float(row.get("RSI14")),
        k=_opt_float(row.get("K")),
        d=_opt_float(row.get("D")),
        j=_opt_float(row.get("J")),
        boll_upper=_opt_float(row.get("BOLL_UPPER")),
        boll_middle=_opt_float(row.get("BOLL_MIDDLE")),
        boll_lower=_opt_float(row.get("BOLL_LOWER")),
        vol_ma5=_opt_float(row.get("VOL_MA5")),
        vol_ma10=_opt_float(row.get("VOL_MA10")),
        volume_ratio=_opt_float(row.get("VOLUME_RATIO")),
    )
