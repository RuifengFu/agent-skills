"""Alert rule and history data models."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class AlertOperator(str, Enum):
    """Comparison operators for alert thresholds."""

    GT = ">"      # greater than
    LT = "<"      # less than
    GTE = ">="    # greater than or equal
    LTE = "<="    # less than or equal
    CROSS_UP = "cross_up"    # crosses above threshold (was below, now above)
    CROSS_DOWN = "cross_down"  # crosses below threshold (was above, now below)


class AlertSignal(str, Enum):
    """Supported indicator/signal types for alerts."""

    # Price
    PRICE = "price"
    CHANGE_PCT = "change_pct"
    
    # Moving averages
    PRICE_VS_MA5 = "price_vs_ma5"
    PRICE_VS_MA10 = "price_vs_ma10"
    PRICE_VS_MA20 = "price_vs_ma20"
    PRICE_VS_MA60 = "price_vs_ma60"
    MA5_VS_MA10 = "ma5_vs_ma10"   # golden cross / dead cross
    MA5_VS_MA20 = "ma5_vs_ma20"
    MA10_VS_MA20 = "ma10_vs_ma20"
    
    # MACD
    MACD_DIF = "macd_dif"
    MACD_DEA = "macd_dea"
    MACD_HIST = "macd_hist"
    MACD_GOLDEN_CROSS = "macd_golden_cross"  # DIF crosses above DEA
    MACD_DEAD_CROSS = "macd_dead_cross"    # DIF crosses below DEA
    
    # RSI
    RSI = "rsi"
    RSI_OVERSOLD = "rsi_oversold"   # RSI < 30
    RSI_OVERBOUGHT = "rsi_overbought"  # RSI > 70
    RSI_CROSS_50 = "rsi_cross_50"     # RSI crosses 50 (strength direction change)
    
    # KDJ
    KDJ_GOLDEN_CROSS = "kdj_golden_cross"  # K crosses above D
    KDJ_DEAD_CROSS = "kdj_dead_cross"      # K crosses below D
    KDJ_OVERSOLD = "kdj_oversold"  # K < 20
    KDJ_OVERBOUGHT = "kdj_overbought"  # K > 80
    
    # BOLL
    PRICE_VS_BOLL_UPPER = "price_vs_boll_upper"
    PRICE_VS_BOLL_LOWER = "price_vs_boll_lower"
    PRICE_VS_BOLL_MIDDLE = "price_vs_boll_middle"
    BOLL_BREAK_UP = "boll_break_up"   # price breaks above upper band
    BOLL_BREAK_DOWN = "boll_break_down"  # price breaks below lower band
    
    # Volume
    VOLUME_RATIO = "volume_ratio"  # today's volume / 5-day avg volume
    VOLUME_SPIKE = "volume_spike"  # volume ratio > threshold


class AlertDirection(str, Enum):
    """Alert direction: trigger when signal goes up or down."""

    ANY = "any"       # trigger on both directions
    UP = "up"         # trigger when signal rises above threshold
    DOWN = "down"     # trigger when signal falls below threshold


@dataclass
class AlertRule:
    """A single alert rule for one stock + one indicator."""

    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    code: str = ""
    name: str = ""  # stock name for display
    signal: AlertSignal = AlertSignal.RSI
    operator: AlertOperator = AlertOperator.LT
    threshold: float = 30.0
    direction: AlertDirection = AlertDirection.ANY
    enabled: bool = True
    cooldown_minutes: int = 60  # don't re-fire within this window
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    # Last triggered timestamp (ISO string), used for cooldown
    last_triggered: Optional[str] = None
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "signal": self.signal.value,
            "operator": self.operator.value,
            "threshold": self.threshold,
            "direction": self.direction.value,
            "enabled": self.enabled,
            "cooldown_minutes": self.cooldown_minutes,
            "created_at": self.created_at,
            "last_triggered": self.last_triggered,
        }
    
    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> AlertRule:
        return cls(
            id=d.get("id", str(uuid.uuid4())[:8]),
            code=d.get("code", ""),
            name=d.get("name", ""),
            signal=AlertSignal(d.get("signal", AlertSignal.RSI.value)),
            operator=AlertOperator(d.get("operator", AlertOperator.LT.value)),
            threshold=float(d.get("threshold", 30.0)),
            direction=AlertDirection(d.get("direction", AlertDirection.ANY.value)),
            enabled=d.get("enabled", True),
            cooldown_minutes=int(d.get("cooldown_minutes", 60)),
            created_at=d.get("created_at", datetime.now().isoformat()),
            last_triggered=d.get("last_triggered"),
        )


@dataclass
class AlertFired:
    """Record of a triggered alert."""

    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    rule_id: str = ""
    code: str = ""
    name: str = ""
    signal: str = ""
    message: str = ""
    triggered_at: str = field(default_factory=lambda: datetime.now().isoformat())
    snapshot: dict[str, Any] = field(default_factory=dict)  # indicator values at trigger time
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "rule_id": self.rule_id,
            "code": self.code,
            "name": self.name,
            "signal": self.signal,
            "message": self.message,
            "triggered_at": self.triggered_at,
            "snapshot": self.snapshot,
        }
