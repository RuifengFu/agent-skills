"""Data fetching utilities for China A-share stock monitoring."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional
import hashlib
import pickle

import pandas as pd

try:
    import akshare as ak
except ImportError as exc:  # pragma: no cover - import is environment specific
    raise RuntimeError("AKShare is required. Install with: pip install akshare") from exc


CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"


@dataclass
class StockBasicInfo:
    """Basic stock metadata and snapshot fields used by the UI list."""

    code: str
    name: str
    market: str
    last_price: Optional[float]
    change_percent: Optional[float]
    turnover_rate: Optional[float]
    total_market_value: Optional[float]
    circulating_market_value: Optional[float]


@dataclass
class StockQuote:
    """Real-time quote snapshot for a single stock."""

    code: str
    name: str
    market: str
    last_price: Optional[float]
    open_price: Optional[float]
    high_price: Optional[float]
    low_price: Optional[float]
    prev_close: Optional[float]
    change: Optional[float]
    change_percent: Optional[float]
    volume: Optional[float]
    amount: Optional[float]
    timestamp: str


class LocalTTLCache:
    """A lightweight filesystem TTL cache for Python objects."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.pkl"

    def get(self, key: str, max_age_seconds: int) -> Any:
        """Return cached value if found and not expired."""
        cache_path = self._cache_path(key)
        if not cache_path.exists():
            return None

        try:
            with cache_path.open("rb") as handle:
                payload = pickle.load(handle)
        except Exception:
            return None

        cached_at = payload.get("cached_at")
        if not isinstance(cached_at, datetime):
            return None

        age_seconds = (datetime.now() - cached_at).total_seconds()
        if age_seconds > max_age_seconds:
            return None
        return payload.get("value")

    def set(self, key: str, value: Any) -> None:
        """Save a value into cache with current timestamp."""
        cache_path = self._cache_path(key)
        payload = {"cached_at": datetime.now(), "value": value}
        with cache_path.open("wb") as handle:
            pickle.dump(payload, handle)


_CACHE = LocalTTLCache(CACHE_DIR)


def _to_float(value: Any) -> Optional[float]:
    """Convert AKShare cell value into float safely."""
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(numeric):
        return None
    return numeric


def _normalize_code(code: str) -> str:
    """Normalize stock code and strip market prefixes."""
    raw = code.strip().lower()
    for prefix in ("sh", "sz", "bj"):
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
            break
    if raw.endswith(".0"):
        raw = raw[:-2]
    digits_only = "".join(ch for ch in raw if ch.isdigit())
    if digits_only:
        raw = digits_only
    return raw.zfill(6)


def _infer_market(code: str) -> str:
    """Infer market by common A-share code prefixes."""
    if code.startswith(("60", "68")):
        return "SSE"
    if code.startswith(("00", "30")):
        return "SZSE"
    if code.startswith(("4", "8")):
        return "BSE"
    return "UNKNOWN"


def _to_tx_symbol(code: str) -> str:
    """Convert normalized code to Tencent symbol format."""
    market = _infer_market(code)
    if market == "SSE":
        return f"sh{code}"
    if market in {"SZSE", "BSE"}:
        return f"sz{code}"
    return f"sz{code}"


def _valid_spot_dataframe(df: Any) -> bool:
    """Check if a spot dataframe contains required fields."""
    return isinstance(df, pd.DataFrame) and not df.empty and {"代码", "名称"}.issubset(df.columns)


def _get_spot_dataframe(max_age_seconds: int = 10) -> pd.DataFrame:
    """Fetch full A-share snapshot with cache and multi-source fallback."""
    cache_key = "spot:all"
    cached_df = _CACHE.get(cache_key, max_age_seconds=max_age_seconds)
    if _valid_spot_dataframe(cached_df):
        return cached_df

    errors: list[str] = []
    for fetcher_name, fetcher in (
        ("stock_zh_a_spot_em", ak.stock_zh_a_spot_em),
        ("stock_zh_a_spot", ak.stock_zh_a_spot),
    ):
        try:
            fetched = fetcher()
            if _valid_spot_dataframe(fetched):
                _CACHE.set(cache_key, fetched)
                return fetched
            errors.append(f"{fetcher_name} returned empty or invalid dataframe")
        except Exception as exc:  # pragma: no cover - depends on remote endpoints
            errors.append(f"{fetcher_name}: {exc}")

    stale_df = _CACHE.get(cache_key, max_age_seconds=24 * 3600)
    if _valid_spot_dataframe(stale_df):
        return stale_df

    raise RuntimeError("Failed to fetch market snapshot: " + " | ".join(errors[:2]))


def get_all_stocks(max_age_seconds: int = 300) -> list[StockBasicInfo]:
    """Get all A-share stocks across SSE/SZSE/BSE and cache parsed results."""
    cache_key = "stocks:all"
    cached_items = _CACHE.get(cache_key, max_age_seconds=max_age_seconds)
    if isinstance(cached_items, list):
        return cached_items

    records: list[StockBasicInfo] = []

    try:
        df = _get_spot_dataframe(max_age_seconds=15)
        for _, row in df.iterrows():
            raw_code = str(row.get("代码", "")).strip()
            code = _normalize_code(raw_code) if raw_code else ""
            name = str(row.get("名称", "")).strip()
            if not code or not name:
                continue

            records.append(
                StockBasicInfo(
                    code=code,
                    name=name,
                    market=_infer_market(code),
                    last_price=_to_float(row.get("最新价")),
                    change_percent=_to_float(row.get("涨跌幅")),
                    turnover_rate=_to_float(row.get("换手率")),
                    total_market_value=_to_float(row.get("总市值")),
                    circulating_market_value=_to_float(row.get("流通市值")),
                )
            )
    except Exception:
        try:
            basic_df = ak.stock_info_a_code_name()
        except Exception as exc:
            raise RuntimeError(f"Failed to fetch stock list: {exc}") from exc

        for _, row in basic_df.iterrows():
            code = _normalize_code(str(row.get("code", "")))
            name = str(row.get("name", "")).strip()
            if not code or not name:
                continue
            records.append(
                StockBasicInfo(
                    code=code,
                    name=name,
                    market=_infer_market(code),
                    last_price=None,
                    change_percent=None,
                    turnover_rate=None,
                    total_market_value=None,
                    circulating_market_value=None,
                )
            )

    records.sort(key=lambda item: item.code)
    _CACHE.set(cache_key, records)
    return records


def get_stock_quote(code: str, max_age_seconds: int = 8) -> Optional[StockQuote]:
    """Get quote for one stock code, falling back to latest daily bar."""
    normalized_code = _normalize_code(code)
    cache_key = f"quote:{normalized_code}"
    cached_quote = _CACHE.get(cache_key, max_age_seconds=max_age_seconds)
    if isinstance(cached_quote, StockQuote):
        return cached_quote

    try:
        df = _get_spot_dataframe(max_age_seconds=5)
        code_series = df["代码"].astype(str).map(_normalize_code)
        match = df[code_series == normalized_code]
        if not match.empty:
            row = match.iloc[0]
            quote = StockQuote(
                code=normalized_code,
                name=str(row.get("名称", "")).strip(),
                market=_infer_market(normalized_code),
                last_price=_to_float(row.get("最新价")),
                open_price=_to_float(row.get("今开")),
                high_price=_to_float(row.get("最高")),
                low_price=_to_float(row.get("最低")),
                prev_close=_to_float(row.get("昨收")),
                change=_to_float(row.get("涨跌额")),
                change_percent=_to_float(row.get("涨跌幅")),
                volume=_to_float(row.get("成交量")),
                amount=_to_float(row.get("成交额")),
                timestamp=datetime.now().isoformat(timespec="seconds"),
            )
            _CACHE.set(cache_key, quote)
            return quote
    except Exception:
        pass

    history = get_stock_history(normalized_code, days=30, max_age_seconds=900)
    if history.empty:
        return None

    last_row = history.iloc[-1]
    prev_close = _to_float(history.iloc[-2]["close"]) if len(history) > 1 else None
    last_close = _to_float(last_row.get("close"))
    change = None
    change_percent = None
    if last_close is not None and prev_close not in (None, 0):
        change = last_close - prev_close
        change_percent = change / prev_close * 100

    quote = StockQuote(
        code=normalized_code,
        name="",
        market=_infer_market(normalized_code),
        last_price=last_close,
        open_price=_to_float(last_row.get("open")),
        high_price=_to_float(last_row.get("high")),
        low_price=_to_float(last_row.get("low")),
        prev_close=prev_close,
        change=change,
        change_percent=change_percent,
        volume=_to_float(last_row.get("volume")),
        amount=_to_float(last_row.get("amount")),
        timestamp=datetime.now().isoformat(timespec="seconds"),
    )
    _CACHE.set(cache_key, quote)
    return quote


def get_stock_history(code: str, days: int = 60, max_age_seconds: int = 1800) -> pd.DataFrame:
    """Get historical daily K-line data with cache and source fallback."""
    normalized_code = _normalize_code(code)
    safe_days = max(20, min(days, 1000))
    cache_key = f"history:{normalized_code}:{safe_days}"
    cached_history = _CACHE.get(cache_key, max_age_seconds=max_age_seconds)
    if isinstance(cached_history, pd.DataFrame):
        return cached_history.copy()

    end_day = date.today()
    start_day = end_day - timedelta(days=safe_days * 3)

    raw_df: Optional[pd.DataFrame] = None
    errors: list[str] = []

    try:
        raw_df = ak.stock_zh_a_hist(
            symbol=normalized_code,
            period="daily",
            start_date=start_day.strftime("%Y%m%d"),
            end_date=end_day.strftime("%Y%m%d"),
            adjust="qfq",
        )
    except Exception as exc:
        errors.append(f"stock_zh_a_hist: {exc}")

    if raw_df is None or raw_df.empty:
        try:
            raw_df = ak.stock_zh_a_hist_tx(
                symbol=_to_tx_symbol(normalized_code),
                start_date=start_day.strftime("%Y%m%d"),
                end_date=end_day.strftime("%Y%m%d"),
            )
        except Exception as exc:
            errors.append(f"stock_zh_a_hist_tx: {exc}")

    if raw_df is None or raw_df.empty:
        if errors:
            raise RuntimeError(f"Failed to fetch history for {normalized_code}: {' | '.join(errors[:2])}")
        return pd.DataFrame()

    if "日期" in raw_df.columns:
        rename_map = {
            "日期": "date",
            "开盘": "open",
            "收盘": "close",
            "最高": "high",
            "最低": "low",
            "成交量": "volume",
            "成交额": "amount",
            "振幅": "amplitude",
            "涨跌幅": "change_percent",
            "涨跌额": "change_amount",
            "换手率": "turnover_rate",
        }
        history = raw_df.rename(columns=rename_map)
    else:
        history = raw_df.rename(
            columns={
                "date": "date",
                "open": "open",
                "close": "close",
                "high": "high",
                "low": "low",
                "amount": "amount",
                "volume": "volume",
            }
        )

    required_columns = [
        "date",
        "open",
        "close",
        "high",
        "low",
        "volume",
        "amount",
        "amplitude",
        "change_percent",
        "change_amount",
        "turnover_rate",
    ]

    for column in required_columns:
        if column not in history.columns:
            history[column] = pd.NA

    history = history[required_columns].copy()
    history["date"] = pd.to_datetime(history["date"], errors="coerce")
    numeric_cols = [col for col in required_columns if col != "date"]
    history[numeric_cols] = history[numeric_cols].apply(pd.to_numeric, errors="coerce")
    history = history.dropna(subset=["date"]).sort_values("date").tail(safe_days).reset_index(drop=True)

    _CACHE.set(cache_key, history)
    return history.copy()
