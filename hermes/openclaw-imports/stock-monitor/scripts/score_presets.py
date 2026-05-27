"""Scoring strategy presets for the multi-factor scoring engine.

Provides predefined weight configurations for different investment styles:
  - institutional: default (40/25/20/15) — detect institutional accumulation
  - momentum:     prioritize trend + volume momentum
  - value:        focus on accumulation at reasonable prices
  - technical:    technical indicators only, no institutional data
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Strategy definitions
# ---------------------------------------------------------------------------

# Factor weights: main_flow / trend / volume_price / sentiment
STRATEGIES: dict[str, dict[str, Any]] = {
    "institutional": {
        "name": "机构跟随 (Institutional)",
        "description": (
            "默认策略，专注机构主力信号。 "
            "权重分配：主力信号 40% + 趋势强度 25% + 量价配合 20% + 情绪 15%。"
            "适合选机构持续流入、均线多头排列的股票。"
        ),
        "weights": {
            "main_flow": 0.40,
            "trend": 0.25,
            "volume_price": 0.20,
            "sentiment": 0.15,
        },
        "suitable_for": "机构建仓票、趋势白马股",
        "tags": ["institutional", "主力", "机构"],
    },
    "momentum": {
        "name": "动量策略 (Momentum)",
        "description": (
            "偏重趋势强度和量价配合，捕捉短期动量爆发。 "
            "权重分配：趋势强度 40% + 量价配合 35% + 主力信号 15% + 情绪 10%。"
            "适合追强势股、突破形态、短线交易。"
        ),
        "weights": {
            "main_flow": 0.15,
            "trend": 0.40,
            "volume_price": 0.35,
            "sentiment": 0.10,
        },
        "suitable_for": "短线强势股、突破票、动量交易",
        "tags": ["momentum", "动量", "短线", "突破"],
    },
    "value": {
        "name": "价值潜伏 (Value)",
        "description": (
            "专注低价积累型标的，适合左侧布局。 "
            "权重分配：主力信号 45% + 情绪 25% + 趋势强度 20% + 量价配合 10%。"
            "适合潜伏还未启动的价值股、机构悄悄吸筹的股票。"
        ),
        "weights": {
            "main_flow": 0.45,
            "trend": 0.20,
            "volume_price": 0.10,
            "sentiment": 0.25,
        },
        "suitable_for": "价值潜伏、左侧布局、机构吸筹",
        "tags": ["value", "价值", "潜伏", "左侧"],
    },
    "technical": {
        "name": "技术分析 (Technical)",
        "description": (
            "纯技术指标评分，不依赖资金流数据。 "
            "权重分配：趋势强度 45% + 量价配合 35% + 情绪 20%。"
            "适用于资金流数据缺失或不稳定的市场环境。"
        ),
        "weights": {
            "main_flow": 0.00,
            "trend": 0.45,
            "volume_price": 0.35,
            "sentiment": 0.20,
        },
        "suitable_for": "无资金流数据的票、技术选股",
        "tags": ["technical", "技术", "无资金流"],
    },
}


@dataclass
class ValidationResult:
    """Result of weight validation."""

    valid: bool
    error: str | None = None
    normalized: dict[str, float] | None = None


def validate_weights(weights: dict[str, float]) -> ValidationResult:
    """Validate and normalize custom weight configuration.

    Args:
        weights: dict with keys main_flow, trend, volume_price, sentiment

    Returns:
        ValidationResult with normalized weights or error message.
    """
    REQUIRED_KEYS = {"main_flow", "trend", "volume_price", "sentiment"}
    missing = REQUIRED_KEYS - set(weights.keys())
    if missing:
        return ValidationResult(
            valid=False,
            error=f"Missing required weight keys: {missing}. "
                  f"Required keys: {REQUIRED_KEYS}",
        )

    # Check all values are numeric and non-negative
    for key in REQUIRED_KEYS:
        try:
            val = float(weights[key])
            if val < 0:
                return ValidationResult(
                    valid=False,
                    error=f"Weight '{key}' must be non-negative, got {val}",
                )
        except (TypeError, ValueError):
            return ValidationResult(
                valid=False,
                error=f"Weight '{key}' must be a number, got {weights[key]}",
            )

    # Normalize so they sum to 1.0
    total = sum(weights[k] for k in REQUIRED_KEYS)
    if total <= 0:
        return ValidationResult(
            valid=False,
            error="Sum of weights must be positive, got 0",
        )

    normalized = {k: weights[k] / total for k in REQUIRED_KEYS}
    return ValidationResult(valid=True, normalized=normalized)


def get_strategy(name: str) -> dict[str, Any] | None:
    """Get a strategy preset by name."""
    return STRATEGIES.get(name)


def list_strategies() -> list[dict[str, Any]]:
    """Return all strategies as a list of dicts (for API response)."""
    result = []
    for key, strat in STRATEGIES.items():
        result.append({
            "id": key,
            "name": strat["name"],
            "description": strat["description"],
            "weights": strat["weights"],
            "suitable_for": strat["suitable_for"],
            "tags": strat["tags"],
        })
    return result
