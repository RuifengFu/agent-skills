"""Multi-factor institutional-grade scoring engine for China A-share stocks.

Scoring methodology:
  总评分 = 主力信号得分(40%) + 趋势强度(25%) + 量价配合(20%) + 情绪(15%)

Primary goal: detect institutional (主力) accumulation signals and rank stocks
by the strength and sustainability of institutional involvement.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import pandas as pd

from institutional_tracker import (
    InstitutionalSignals,
    extract_institutional_signals,
    get_market_main_flow_rank,
)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class FactorBreakdown:
    """Detailed breakdown of each scoring factor."""

    # 主力信号 (0-100)
    main_flow_score: float = 0.0
    main_flow_5d_score: float = 0.0
    accumulation_days_score: float = 0.0
    main_pct_score: float = 0.0
    volume_main_ratio_score: float = 0.0

    # 趋势强度 (0-100)
    ma_alignment_score: float = 0.0
    boll_position_score: float = 0.0
    kdj_trend_score: float = 0.0

    # 量价配合 (0-100)
    price_volume_health_score: float = 0.0
    rsi_strength_score: float = 0.0
    macd_momentum_score: float = 0.0

    # 情绪 (0-100)
    turnover_health_score: float = 0.0
    change_momentum_score: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {
            # 主力信号
            "main_flow_score": round(self.main_flow_score, 2),
            "main_flow_5d_score": round(self.main_flow_5d_score, 2),
            "accumulation_days_score": round(self.accumulation_days_score, 2),
            "main_pct_score": round(self.main_pct_score, 2),
            "volume_main_ratio_score": round(self.volume_main_ratio_score, 2),
            # 趋势强度
            "ma_alignment_score": round(self.ma_alignment_score, 2),
            "boll_position_score": round(self.boll_position_score, 2),
            "kdj_trend_score": round(self.kdj_trend_score, 2),
            # 量价配合
            "price_volume_health_score": round(self.price_volume_health_score, 2),
            "rsi_strength_score": round(self.rsi_strength_score, 2),
            "macd_momentum_score": round(self.macd_momentum_score, 2),
            # 情绪
            "turnover_health_score": round(self.turnover_health_score, 2),
            "change_momentum_score": round(self.change_momentum_score, 2),
        }


@dataclass
class StockScore:
    """Complete score result for one stock."""

    code: str
    name: str = ""
    total_score: float = 0.0           # 0-100 weighted total
    # Component scores (0-100)
    main_score: float = 0.0            # 主力信号（权重40%）
    trend_score: float = 0.0           # 趋势强度（权重25%）
    volume_price_score: float = 0.0    # 量价配合（权重20%）
    sentiment_score: float = 0.0        # 情绪（权重15%）
    # Factor breakdown
    factors: FactorBreakdown = field(default_factory=FactorBreakdown)
    # Raw signals
    main_signals: Optional[dict] = None  # raw InstitutionalSignals as dict
    indicators: Optional[dict] = None   # raw technical indicators as dict
    rank: Optional[int] = None           # rank in batch (1-based)
    scored_at: str = field(
        default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    error: Optional[str] = None          # error message if scoring failed

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "total_score": round(self.total_score, 2),
            "main_score": round(self.main_score, 2),
            "trend_score": round(self.trend_score, 2),
            "volume_price_score": round(self.volume_price_score, 2),
            "sentiment_score": round(self.sentiment_score, 2),
            "factors": self.factors.to_dict(),
            "main_signals": self.main_signals,
            "indicators": self.indicators,
            "rank": self.rank,
            "scored_at": self.scored_at,
            "error": self.error,
        }


# ---------------------------------------------------------------------------
# Scoring weights (can be overridden)
# ---------------------------------------------------------------------------

DEFAULT_WEIGHTS = {
    "main_flow": 0.40,      # 主力信号
    "trend": 0.25,          # 趋势强度
    "volume_price": 0.20,   # 量价配合
    "sentiment": 0.15,      # 情绪
}


# ---------------------------------------------------------------------------
# Core scoring logic
# ---------------------------------------------------------------------------

def _score_main_signals(inst: InstitutionalSignals | None) -> tuple[float, FactorBreakdown]:
    """Score institutional (主力) signals.
    
    Weight: 40% of total score.
    Sub-factors:
      - main_net_flow: absolute main fund net flow (log-scaled) × 30
      - main_net_flow_5d: 5-day cumulative main flow × 20
      - accumulation_days: continuous accumulation days × 15
      - main_net_flow_pct: main flow % × 20
      - volume_main_ratio: % of volume from main funds × 15
    """
    factors = FactorBreakdown()

    if inst is None:
        return 0.0, factors

    # 1. Main net flow absolute amount (log scale, max ~100B)
    # Score = min(100, log10(abs(flow)+1) * 10) × 0.30
    flow = inst.main_net_flow
    if abs(flow) > 0:
        flow_score = min(100.0, math.log10(abs(flow) + 1) * 9.0)
        # Positive flow = good, negative = bad
        if flow < 0:
            flow_score = -flow_score * 0.5  # penalize outflow
        flow_score = max(0.0, flow_score)
    else:
        flow_score = 0.0
    factors.main_flow_score = flow_score * 0.30

    # 2. 5-day cumulative main flow
    # Score by magnitude relative to typical flow (assume 1B = typical)
    flow_5d = inst.main_net_flow_5d
    flow_5d_score = min(100.0, abs(flow_5d) / 1e9 * 50.0) if abs(flow_5d) > 0 else 0.0
    if flow_5d < 0:
        flow_5d_score = flow_5d_score * 0.3  # penalize outflow
    factors.main_flow_5d_score = max(0.0, flow_5d_score) * 0.20

    # 3. Continuous accumulation days (max 10 days)
    days = min(inst.main_accumulation_days, 10)
    accum_score = days * 10.0  # 10 days = 100
    factors.accumulation_days_score = accum_score * 0.15

    # 4. Main flow percentage (net as % of total turnover)
    pct = abs(inst.main_net_flow_pct)
    if inst.main_net_flow_pct < 0:
        # Negative main flow is bad - heavy penalty
        pct_score = max(0.0, (pct - 5.0) * 2.0)  # starts penalizing at 5%
    else:
        # Positive flow: 0-20% is ideal range
        if pct <= 20:
            pct_score = pct * 5.0
        else:
            pct_score = max(0.0, 100.0 - (pct - 20.0) * 1.5)
    factors.main_pct_score = pct_score * 0.20

    # 5. Volume from main funds ratio
    # The main_net_flow_pct is essentially this ratio
    vol_ratio = max(0.0, inst.main_net_flow_pct)
    if vol_ratio <= 30:
        vol_score = vol_ratio * 3.0 / 100 * 100
    else:
        vol_score = max(0.0, 90.0 - (vol_ratio - 30) * 1.5)
    factors.volume_main_ratio_score = vol_score * 0.15

    # Weighted sum
    total = (
        factors.main_flow_score +
        factors.main_flow_5d_score +
        factors.accumulation_days_score +
        factors.main_pct_score +
        factors.volume_main_ratio_score
    )
    return min(100.0, total), factors


def _score_trend(indicators: dict[str, Any]) -> tuple[float, FactorBreakdown]:
    """Score trend strength from technical indicators.
    
    Weight: 25% of total score.
    """
    factors = FactorBreakdown()

    ma5 = float(indicators.get("ma5") or 0)
    ma10 = float(indicators.get("ma10") or 0)
    ma20 = float(indicators.get("ma20") or 0)
    ma60 = float(indicators.get("ma60") or 0)
    close = float(indicators.get("close") or 0)
    boll_upper = float(indicators.get("boll_upper") or 0)
    boll_middle = float(indicators.get("boll_middle") or 0)
    boll_lower = float(indicators.get("boll_lower") or 0)
    k = float(indicators.get("k") or 50)
    d = float(indicators.get("d") or 50)
    j = float(indicators.get("j") or 50)

    # 1. MA alignment (0-100)
    # Measures how many MAs are in ascending order
    ma_score = 0.0
    if close > ma5 > 0:
        ma_score += 25
    if close > ma10 > 0:
        ma_score += 20
    if close > ma20 > 0:
        ma_score += 20
    if close > ma60 > 0:
        ma_score += 20
    if ma5 > ma10 > 0:
        ma_score += 15  # golden cross formation
    factors.ma_alignment_score = ma_score

    # 2. BOLL position (0-100)
    # Ideal: close between middle and upper band
    if boll_lower > 0 and close > 0:
        boll_range = boll_upper - boll_lower
        if boll_range > 0:
            boll_pos = (close - boll_lower) / boll_range * 100
            # Score: 40-80 range is best (not too close to lower, not touching upper)
            if 40 <= boll_pos <= 80:
                boll_score = 100.0 - abs(boll_pos - 60) * 2.5
            elif boll_pos < 40:
                boll_score = max(0, boll_pos * 2.0)
            else:  # > 80
                boll_score = max(0, 100.0 - (boll_pos - 80) * 3.0)
        else:
            boll_score = 50.0
    else:
        boll_score = 50.0
    factors.boll_position_score = boll_score

    # 3. KDJ trend (0-100)
    # Score based on K value and direction
    kdj_score = 0.0
    if k > d:  # bullish alignment
        kdj_score += 50
    if k > 50:  # above center = bullish
        kdj_score += 30
    # J measures momentum: 50-100 is healthy momentum
    if 50 <= j <= 100:
        kdj_score += 20
    elif j > 100:  # overbought
        kdj_score += 5
    elif j < 20:  # oversold - potential bounce
        kdj_score += 15
    factors.kdj_trend_score = kdj_score

    total = (
        factors.ma_alignment_score * 0.35 +
        factors.boll_position_score * 0.30 +
        factors.kdj_trend_score * 0.35
    )
    return min(100.0, total), factors


def _score_volume_price(
    indicators: dict[str, Any],
    inst: InstitutionalSignals | None,
) -> tuple[float, FactorBreakdown]:
    """Score volume-price coordination.
    
    Weight: 20% of total score.
    """
    factors = FactorBreakdown()

    close = float(indicators.get("close") or 0)
    rsi = float(indicators.get("rsi14") or 50)
    macd_hist = float(indicators.get("macd_hist") or 0)
    volume_ratio = float(indicators.get("volume_ratio") or 1)
    ma20 = float(indicators.get("ma20") or 0)
    change_pct = float(indicators.get("change_percent") or 0)

    # 1. Volume-health (0-100)
    # Ideal: volume ratio 1.5-3x, not too low (no interest) or too high (>5x = possible distribution)
    vol_score = 0.0
    if volume_ratio > 0:
        if 1.0 <= volume_ratio <= 3.0:
            vol_score = 100.0
        elif volume_ratio < 1.0:
            vol_score = max(0, volume_ratio * 80.0)
        else:  # > 3.0
            vol_score = max(0, 100.0 - (volume_ratio - 3.0) * 15.0)
    factors.price_volume_health_score = vol_score

    # 2. RSI strength zone (0-100)
    # Ideal: 40-65 for accumulation/bull start (not overbought)
    # Score based on RSI being in healthy accumulation zone
    if 40 <= rsi <= 65:
        rsi_score = 100.0
    elif 30 <= rsi < 40:
        rsi_score = 60 + (rsi - 30) * 2.0  # oversold but recovering
    elif 65 < rsi <= 75:
        rsi_score = 100.0 - (rsi - 65) * 3.0  # getting overbought
    elif rsi > 75:
        rsi_score = max(0, 70 - (rsi - 75) * 4.0)  # strong overbought
    else:
        rsi_score = max(0, (rsi / 30.0) * 60.0)  # deep oversold
    factors.rsi_strength_score = rsi_score

    # 3. MACD momentum (0-100)
    # Positive histogram = bullish momentum
    macd_score = 0.0
    if macd_hist > 0:
        # Scale: 0-0.5 typical, >1.0 strong
        macd_score = min(100.0, macd_hist / 0.5 * 80.0) if macd_hist < 0.5 else min(100.0, 80.0 + (macd_hist - 0.5) * 40.0)
    else:
        # Negative = bearish
        macd_score = max(0.0, 50.0 + macd_hist / 0.5 * 50.0)
    factors.macd_momentum_score = macd_score

    total = (
        factors.price_volume_health_score * 0.30 +
        factors.rsi_strength_score * 0.35 +
        factors.macd_momentum_score * 0.35
    )
    return min(100.0, total), factors


def _score_sentiment(
    indicators: dict[str, Any],
    inst: InstitutionalSignals | None,
) -> tuple[float, FactorBreakdown]:
    """Score market sentiment and turnover health.
    
    Weight: 15% of total score.
    """
    factors = FactorBreakdown()

    turnover_rate = float(indicators.get("turnover_rate") or 0)
    change_pct = float(indicators.get("change_percent") or 0)
    volume_ratio = float(indicators.get("volume_ratio") or 1)
    turnover_raw = indicators.get("turnover_rate")

    # 1. Turnover health (0-100)
    # Ideal: 3-8% = active but not speculative
    # Low turnover (<1%) = lack of interest
    # High turnover (>15%) = possible distribution
    if turnover_raw is None:
        turnover_score = 70.0  # unknown = neutral
    elif 3.0 <= turnover_rate <= 8.0:
        turnover_score = 100.0
    elif turnover_rate < 3.0:
        turnover_score = max(0, turnover_rate / 3.0 * 80.0)
    else:  # > 8%
        turnover_score = max(0, 100.0 - (turnover_rate - 8.0) * 5.0)
    factors.turnover_health_score = turnover_score

    # 2. Price change momentum (0-100)
    # Ideal: +2% to +7% = strong accumulation + price rise
    # Not too flat, not limit-up (possible manipulation)
    if 2.0 <= abs(change_pct) <= 7.0:
        change_score = 100.0
    elif 0.5 <= abs(change_pct) < 2.0:
        change_score = 70.0
    elif abs(change_pct) < 0.5:
        change_score = abs(change_pct) / 0.5 * 60.0
    elif 7.0 < abs(change_pct) <= 10.0:
        change_score = max(0, 100.0 - (abs(change_pct) - 7.0) * 10.0)
    else:  # >10% limit up/down
        change_score = max(0, 50.0 - (abs(change_pct) - 10.0) * 5.0)
    
    # Direction: positive change in accumulation context is better
    if change_pct < 0:
        change_score *= 0.8  # penalize negative momentum slightly
    factors.change_momentum_score = change_score

    total = (
        factors.turnover_health_score * 0.50 +
        factors.change_momentum_score * 0.50
    )
    return min(100.0, total), factors


def score_stock(
    code: str,
    name: str = "",
    indicators: Optional[dict[str, Any]] = None,
    inst_signals: Optional[InstitutionalSignals] = None,
    weights: Optional[dict[str, float]] = None,
) -> StockScore:
    """Compute the institutional multi-factor score for a single stock.
    
    Args:
        code: Stock code
        name: Stock name for display
        indicators: Technical indicator snapshot dict (from analysis result)
        inst_signals: Institutional signals from money flow data
        weights: Custom factor weights (default: 40/25/20/15)
        
    Returns:
        StockScore with total + component scores and factor breakdown
    """
    if indicators is None:
        indicators = {}
    if weights is None:
        weights = DEFAULT_WEIGHTS

    # Compute factor-level breakdowns
    main_score, main_factors = _score_main_signals(inst_signals)
    trend_score, trend_factors = _score_trend(indicators)
    vp_score, vp_factors = _score_volume_price(indicators, inst_signals)
    sentiment_score, sentiment_factors = _score_sentiment(indicators, inst_signals)

    # Weighted total
    total = (
        main_score * weights["main_flow"] +
        trend_score * weights["trend"] +
        vp_score * weights["volume_price"] +
        sentiment_score * weights["sentiment"]
    )

    # Merge all factors
    all_factors = FactorBreakdown()
    for src, dst in [
        (main_factors, all_factors),
        (trend_factors, all_factors),
        (vp_factors, all_factors),
        (sentiment_factors, all_factors),
    ]:
        for field_name in [
            "main_flow_score", "main_flow_5d_score", "accumulation_days_score",
            "main_pct_score", "volume_main_ratio_score",
            "ma_alignment_score", "boll_position_score", "kdj_trend_score",
            "price_volume_health_score", "rsi_strength_score", "macd_momentum_score",
            "turnover_health_score", "change_momentum_score",
        ]:
            setattr(dst, field_name, getattr(src, field_name))

    inst_dict = None
    if inst_signals:
        inst_dict = {
            "main_net_flow": inst_signals.main_net_flow,
            "main_net_flow_pct": inst_signals.main_net_flow_pct,
            "main_net_flow_5d": inst_signals.main_net_flow_5d,
            "main_accumulation_days": inst_signals.main_accumulation_days,
            "is_main_accumulating": inst_signals.is_main_accumulating,
        }

    return StockScore(
        code=code,
        name=name,
        total_score=min(100.0, max(0.0, total)),
        main_score=min(100.0, max(0.0, main_score)),
        trend_score=min(100.0, max(0.0, trend_score)),
        volume_price_score=min(100.0, max(0.0, vp_score)),
        sentiment_score=min(100.0, max(0.0, sentiment_score)),
        factors=all_factors,
        main_signals=inst_dict,
        indicators={k: v for k, v in indicators.items() if v is not None},
    )


def score_batch(
    code_to_indicators: dict[str, dict[str, Any]],
    code_to_inst: dict[str, InstitutionalSignals],
    code_to_name: Optional[dict[str, str]] = None,
    weights: Optional[dict[str, float]] = None,
) -> list[StockScore]:
    """Score multiple stocks and return sorted results.
    
    Args:
        code_to_indicators: stock code -> indicator snapshot dict
        code_to_inst: stock code -> institutional signals
        code_to_name: stock code -> stock name
        weights: custom scoring weights
        
    Returns:
        List of StockScore sorted by total_score descending
    """
    if code_to_name is None:
        code_to_name = {}
    if weights is None:
        weights = DEFAULT_WEIGHTS

    results: list[StockScore] = []
    for code, indicators in code_to_indicators.items():
        inst = code_to_inst.get(code)
        name = code_to_name.get(code, "")
        try:
            score = score_stock(
                code=code,
                name=name,
                indicators=indicators,
                inst_signals=inst,
                weights=weights,
            )
            results.append(score)
        except Exception as exc:
            results.append(StockScore(
                code=code,
                name=name,
                error=str(exc),
            ))

    # Sort by total_score descending
    results.sort(key=lambda s: s.total_score, reverse=True)
    
    # Assign ranks
    for i, score in enumerate(results):
        score.rank = i + 1
    
    return results
