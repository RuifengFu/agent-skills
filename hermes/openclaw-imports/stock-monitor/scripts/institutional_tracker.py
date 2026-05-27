"""Institutional investor (主力) tracking using money flow data from AKShare.

This module provides institutional accumulation signal detection for China A-share stocks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import pandas as pd


@dataclass
class InstitutionalSignals:
    """Institutional investor signals for a single stock."""

    code: str
    # Main fund (主力) metrics
    main_net_flow: float           # 主力净流入金额（元）
    main_net_flow_pct: float        # 主力净流入占比（%）
    super_net_flow: float           # 超大单净流入金额（元）
    super_net_flow_pct: float       # 超大单净流入占比（%）
    large_net_flow: float           # 大单净流入金额（元）
    large_net_flow_pct: float       # 大单净流入占比（%）
    # Continuity (n-day sum)
    main_net_flow_5d: float         # 主力5日累计净流入
    main_net_flow_10d: float        # 主力10日累计净流入
    # Volume health
    vol_vs_main_ratio: float        # 主力成交量 / 总成交量（%）
    # Signals
    main_accumulation_days: int     # 连续主力净流入天数
    is_main_accumulating: bool       # 近5日有3天以上主力净流入
    # Rank percentile (0-100) within market
    main_flow_rank: Optional[float] = None  # 主力净流入绝对额全市场排名百分位


def _fetch_money_flow(code: str, days: int = 20) -> Optional[pd.DataFrame]:
    """Fetch money flow history for a stock from AKShare.
    
    Args:
        code: Stock code (e.g. '000001' or '600519')
        days: Number of days to fetch
        
    Returns:
        DataFrame with money flow data, or None if unavailable.
        Columns: 日期, 收盘价, 涨跌幅, 主力净流入-净额, 主力净流入-净占比,
                 超大单净流入-净额, 超大单净流入-净占比, 大单净流入-净额,
                 大单净流入-净占比, 中单净流入-净额, 中单净流入-净占比,
                 小单净流入-净额, 小单净流入-净占比
    """
    try:
        import akshare as ak
        
        # Determine market: SSE (60xxxx/68xxxx) = sh, SZSE (00xxxx/30xxxx) = sz
        code_int = int(code)
        if code.startswith("6") or code.startswith("68"):
            market = "sh"
        else:
            market = "sz"
        
        df = ak.stock_individual_fund_flow(stock=code, market=market)
        if df is None or df.empty:
            return None
        
        # Parse column names (akshare may return with different naming)
        col_map = {}
        for col in df.columns:
            col_lower = col.lower()
            if "日期" in col:
                col_map[col] = "date"
            elif "收盘价" in col:
                col_map[col] = "close"
            elif "涨跌幅" in col:
                col_map[col] = "change_pct"
            elif "主力净流入-净额" in col:
                col_map[col] = "main_net"
            elif "主力净流入-净占比" in col:
                col_map[col] = "main_net_pct"
            elif "超大单净流入-净额" in col:
                col_map[col] = "super_net"
            elif "超大单净流入-净占比" in col:
                col_map[col] = "super_net_pct"
            elif "大单净流入-净额" in col:
                col_map[col] = "large_net"
            elif "大单净流入-净占比" in col:
                col_map[col] = "large_net_pct"
            elif "中单净流入" in col:
                pass  # not needed for primary signals
            elif "小单净流入" in col:
                pass
        
        df = df.rename(columns=col_map)
        
        # Ensure date sorted ascending
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date").tail(days).reset_index(drop=True)
        
        return df
        
    except Exception:
        return None


def extract_institutional_signals(code: str, days: int = 20) -> Optional[InstitutionalSignals]:
    """Extract institutional signals for a given stock.
    
    Args:
        code: Stock code
        days: Number of days to analyze (default 20)
        
    Returns:
        InstitutionalSignals object, or None if data unavailable.
    """
    df = _fetch_money_flow(code, days=days)
    if df is None or len(df) < 5:
        return None
    
    # Latest row
    latest = df.iloc[-1]
    
    # 5-day / 10-day cumulative
    n5 = min(5, len(df))
    n10 = min(10, len(df))
    main_net_5d = df["main_net"].tail(n5).sum() if "main_net" in df.columns else 0.0
    main_net_10d = df["main_net"].tail(n10).sum() if "main_net" in df.columns else 0.0
    
    # Continuous accumulation days
    main_col = "main_net" if "main_net" in df.columns else None
    accum_days = 0
    if main_col:
        for i in range(min(10, len(df))):
            if df[main_col].iloc[-(i+1)] > 0:
                accum_days += 1
            else:
                break
    
    # Count days with main net inflow in last 5 days
    if main_col:
        pos_days_5 = int((df[main_col].tail(5) > 0).sum())
        is_accumulating = pos_days_5 >= 3
    else:
        pos_days_5 = 0
        is_accumulating = False
    
    # Volume-weighted by main ratio
    # (main_net_pct / 100) * volume as proxy for main volume ratio
    main_ratio = float(latest.get("main_net_pct", 0.0))
    
    return InstitutionalSignals(
        code=code,
        main_net_flow=float(latest.get("main_net", 0.0)),
        main_net_flow_pct=float(latest.get("main_net_pct", 0.0)),
        super_net_flow=float(latest.get("super_net", 0.0)),
        super_net_flow_pct=float(latest.get("super_net_pct", 0.0)),
        large_net_flow=float(latest.get("large_net", 0.0)),
        large_net_flow_pct=float(latest.get("large_net_pct", 0.0)),
        main_net_flow_5d=main_net_5d,
        main_net_flow_10d=main_net_10d,
        vol_vs_main_ratio=main_ratio,
        main_accumulation_days=accum_days,
        is_main_accumulating=is_accumulating,
    )


def get_market_main_flow_rank(code: str, top_n: int = 500) -> Optional[float]:
    """Get a stock's main fund net flow rank percentile within top N market stocks.
    
    This is expensive - only call it for stocks already filtered by other criteria.
    
    Returns:
        Percentile rank (0-100), where 100 = highest main net inflow.
        Returns None if computation fails.
    """
    try:
        import akshare as ak
        # Fetch rank for this specific stock's main flow
        # Use latest market summary to get a rough ranking reference
        df_rank = ak.stock_individual_fund_flow_rank(indicator="今日")
        if df_rank is None or df_rank.empty:
            return None
        
        # Find this stock's rank
        code_str = code.zfill(6)
        row = df_rank[df_rank.apply(lambda r: code_str in str(r.values), axis=1)]
        if row.empty:
            # Try approximate matching
            for _, r in df_rank.iterrows():
                for v in r.values:
                    if str(code) in str(v):
                        row = pd.DataFrame([r])
                        break
                if not row.empty:
                    break
        
        if row.empty:
            return None
        
        rank_col = None
        for col in df_rank.columns:
            if "排名" in col or "序号" in col:
                rank_col = col
                break
        
        if rank_col:
            rank_val = float(row[rank_col].values[0])
            total = float(len(df_rank))
            return max(0.0, min(100.0, (1 - rank_val / total) * 100))
        
        return None
        
    except Exception:
        return None
