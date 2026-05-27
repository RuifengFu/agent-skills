"""Tests for scoring API endpoints and strategy presets.

Run with: python -m pytest tests/test_scorer_api.py -v
         or: python tests/test_scorer_api.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure scripts directory is in path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import pytest

# ---------------------------------------------------------------------------
# Imports for testing
# ---------------------------------------------------------------------------
from scorer import score_stock, score_batch, DEFAULT_WEIGHTS, StockScore
from score_presets import (
    STRATEGIES,
    validate_weights,
    get_strategy,
    list_strategies,
    ValidationResult,
)
from institutional_tracker import InstitutionalSignals


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_indicators() -> dict:
    """Sample technical indicator data for testing."""
    return {
        "close": 10.50,
        "ma5": 10.20,
        "ma10": 10.00,
        "ma20": 9.80,
        "ma60": 9.50,
        "rsi14": 55.0,
        "k": 65.0,
        "d": 60.0,
        "j": 75.0,
        "macd_dif": 0.15,
        "macd_dea": 0.10,
        "macd_hist": 0.05,
        "boll_upper": 11.00,
        "boll_middle": 10.50,
        "boll_lower": 10.00,
        "volume_ratio": 2.0,
        "turnover_rate": 5.0,
        "change_percent": 3.5,
    }


@pytest.fixture
def sample_inst_signals() -> InstitutionalSignals:
    """Sample institutional signals for testing."""
    return InstitutionalSignals(
        code="000001",
        main_net_flow=5e8,         # 5亿净流入
        main_net_flow_pct=15.0,    # 15% 净流入占比
        super_net_flow=3e8,
        super_net_flow_pct=9.0,
        large_net_flow=2e8,
        large_net_flow_pct=6.0,
        main_net_flow_5d=2e9,      # 5日累计20亿
        main_net_flow_10d=4e9,
        vol_vs_main_ratio=15.0,
        main_accumulation_days=7,
        is_main_accumulating=True,
    )


# ---------------------------------------------------------------------------
# Test: score_presets module
# ---------------------------------------------------------------------------

class TestScorePresets:
    """Tests for score_presets module."""

    def test_strategies_defined(self):
        """All 4 strategies must be defined."""
        assert set(STRATEGIES.keys()) == {
            "institutional", "momentum", "value", "technical"
        }

    def test_institutional_weights_sum_to_one(self):
        """Institutional weights must sum to 1.0."""
        w = STRATEGIES["institutional"]["weights"]
        total = sum(w.values())
        assert abs(total - 1.0) < 1e-9, f"Sum={total}, expected 1.0"

    def test_momentum_weights_sum_to_one(self):
        """Momentum weights must sum to 1.0."""
        w = STRATEGIES["momentum"]["weights"]
        total = sum(w.values())
        assert abs(total - 1.0) < 1e-9

    def test_value_weights_sum_to_one(self):
        """Value weights must sum to 1.0."""
        w = STRATEGIES["value"]["weights"]
        total = sum(w.values())
        assert abs(total - 1.0) < 1e-9

    def test_technical_weights_sum_to_one(self):
        """Technical weights must sum to 1.0."""
        w = STRATEGIES["technical"]["weights"]
        total = sum(w.values())
        assert abs(total - 1.0) < 1e-9

    def test_technical_main_flow_is_zero(self):
        """Technical strategy should have zero weight on main_flow."""
        w = STRATEGIES["technical"]["weights"]
        assert w["main_flow"] == 0.0

    def test_momentum_trend_highest(self):
        """Momentum strategy should prioritize trend."""
        w = STRATEGIES["momentum"]["weights"]
        assert w["trend"] == max(w.values())

    def test_institutional_main_flow_highest(self):
        """Institutional strategy should prioritize main_flow."""
        w = STRATEGIES["institutional"]["weights"]
        assert w["main_flow"] == max(w.values())

    def test_get_strategy_valid(self):
        """get_strategy returns correct strategy."""
        strat = get_strategy("momentum")
        assert strat is not None
        assert strat["name"] == "动量策略 (Momentum)"

    def test_get_strategy_invalid(self):
        """get_strategy returns None for unknown strategy."""
        assert get_strategy("unknown_strategy") is None

    def test_list_strategies_returns_all(self):
        """list_strategies returns all 4 strategies."""
        strategies = list_strategies()
        ids = [s["id"] for s in strategies]
        assert set(ids) == {"institutional", "momentum", "value", "technical"}

    def test_list_strategies_contains_required_fields(self):
        """Each strategy dict must have required fields."""
        for s in list_strategies():
            assert "id" in s
            assert "name" in s
            assert "description" in s
            assert "weights" in s
            assert "suitable_for" in s
            assert "tags" in s
            # weights must have all 4 keys
            assert set(s["weights"].keys()) == {"main_flow", "trend", "volume_price", "sentiment"}


class TestValidateWeights:
    """Tests for weight validation."""

    def test_valid_weights_normalized(self):
        """Valid weights should be normalized to sum 1.0."""
        raw = {"main_flow": 40, "trend": 25, "volume_price": 20, "sentiment": 15}
        vr = validate_weights(raw)
        assert vr.valid is True
        assert vr.error is None
        assert vr.normalized is not None
        assert abs(sum(vr.normalized.values()) - 1.0) < 1e-9

    def test_missing_keys(self):
        """Missing required keys should be invalid."""
        raw = {"main_flow": 0.5, "trend": 0.3}  # missing volume_price, sentiment
        vr = validate_weights(raw)
        assert vr.valid is False
        assert "Missing required weight keys" in vr.error

    def test_negative_weights(self):
        """Negative weights should be invalid."""
        raw = {"main_flow": -0.5, "trend": 0.5, "volume_price": 0.5, "sentiment": 0.5}
        vr = validate_weights(raw)
        assert vr.valid is False
        assert "non-negative" in vr.error

    def test_zero_sum(self):
        """Zero-sum weights should be invalid."""
        raw = {"main_flow": 0.0, "trend": 0.0, "volume_price": 0.0, "sentiment": 0.0}
        vr = validate_weights(raw)
        assert vr.valid is False
        assert "positive" in vr.error.lower()

    def test_non_numeric(self):
        """Non-numeric values should be invalid."""
        raw = {"main_flow": "bad", "trend": 0.5, "volume_price": 0.3, "sentiment": 0.2}
        vr = validate_weights(raw)
        assert vr.valid is False
        assert "must be a number" in vr.error

    def test_partial_weights_get_normalized(self):
        """Partial weights (summing to != 1.0) get normalized."""
        raw = {"main_flow": 2.0, "trend": 1.0, "volume_price": 1.0, "sentiment": 1.0}
        vr = validate_weights(raw)
        assert vr.valid is True
        assert vr.normalized is not None
        assert abs(sum(vr.normalized.values()) - 1.0) < 1e-9


# ---------------------------------------------------------------------------
# Test: scorer module
# ---------------------------------------------------------------------------

class TestScoreStock:
    """Tests for score_stock function."""

    def test_score_stock_returns_stock_score(self, sample_indicators, sample_inst_signals):
        """score_stock returns a StockScore object."""
        result = score_stock(
            code="000001",
            name="平安银行",
            indicators=sample_indicators,
            inst_signals=sample_inst_signals,
        )
        assert isinstance(result, StockScore)
        assert result.code == "000001"
        assert result.name == "平安银行"

    def test_score_stock_all_scores_in_range(self, sample_indicators, sample_inst_signals):
        """All scores should be in 0-100 range."""
        result = score_stock(
            code="000001",
            name="Test",
            indicators=sample_indicators,
            inst_signals=sample_inst_signals,
        )
        for field in ["total_score", "main_score", "trend_score",
                      "volume_price_score", "sentiment_score"]:
            val = getattr(result, field)
            assert 0.0 <= val <= 100.0, f"{field}={val} out of range"

    def test_score_stock_to_dict(self, sample_indicators, sample_inst_signals):
        """to_dict should produce a serializable dict."""
        result = score_stock(
            code="000001",
            name="Test",
            indicators=sample_indicators,
            inst_signals=sample_inst_signals,
        )
        d = result.to_dict()
        assert isinstance(d, dict)
        assert "code" in d
        assert "total_score" in d
        assert "factors" in d
        assert "scored_at" in d

    def test_score_stock_without_inst(self, sample_indicators):
        """score_stock works without institutional signals."""
        result = score_stock(
            code="000001",
            name="Test",
            indicators=sample_indicators,
            inst_signals=None,
        )
        assert isinstance(result, StockScore)
        assert result.main_score == 0.0  # no inst = 0 main score
        assert result.total_score >= 0.0

    def test_score_stock_with_custom_weights(self, sample_indicators, sample_inst_signals):
        """Custom weights should be used when provided."""
        custom = {"main_flow": 0.0, "trend": 1.0, "volume_price": 0.0, "sentiment": 0.0}
        result = score_stock(
            code="000001",
            name="Test",
            indicators=sample_indicators,
            inst_signals=sample_inst_signals,
            weights=custom,
        )
        # With all weight on trend, total should equal trend_score
        assert abs(result.total_score - result.trend_score) < 0.01

    def test_score_stock_with_empty_indicators(self):
        """score_stock works with empty indicators dict."""
        result = score_stock(code="000001", name="Test", indicators={})
        assert isinstance(result, StockScore)
        assert result.total_score >= 0.0

    def test_score_stock_factor_breakdown(self, sample_indicators, sample_inst_signals):
        """Factor breakdown should have all expected fields."""
        result = score_stock(
            code="000001",
            name="Test",
            indicators=sample_indicators,
            inst_signals=sample_inst_signals,
        )
        factors = result.factors.to_dict()
        expected_keys = [
            "main_flow_score", "main_flow_5d_score", "accumulation_days_score",
            "main_pct_score", "volume_main_ratio_score",
            "ma_alignment_score", "boll_position_score", "kdj_trend_score",
            "price_volume_health_score", "rsi_strength_score", "macd_momentum_score",
            "turnover_health_score", "change_momentum_score",
        ]
        for key in expected_keys:
            assert key in factors, f"Missing factor: {key}"


class TestScoreBatch:
    """Tests for score_batch function."""

    def test_score_batch_returns_sorted_list(self, sample_indicators, sample_inst_signals):
        """Results should be sorted by total_score descending."""
        code_to_ind = {
            "000001": sample_indicators.copy(),
            "000002": {**sample_indicators, "close": 20.0},
            "000003": {**sample_indicators, "close": 5.0},
        }
        code_to_inst = {
            "000001": sample_inst_signals,
            "000002": sample_inst_signals,
            "000003": sample_inst_signals,
        }
        results = score_batch(code_to_ind, code_to_inst)
        assert isinstance(results, list)
        assert len(results) == 3
        # Check descending order
        for i in range(len(results) - 1):
            assert results[i].total_score >= results[i + 1].total_score

    def test_score_batch_assigns_ranks(self, sample_indicators, sample_inst_signals):
        """Each result should have a rank assigned."""
        code_to_ind = {"000001": sample_indicators, "000002": sample_indicators}
        code_to_inst = {"000001": sample_inst_signals, "000002": sample_inst_signals}
        results = score_batch(code_to_ind, code_to_inst)
        ranks = [r.rank for r in results]
        assert ranks == [1, 2]

    def test_score_batch_handles_empty(self):
        """Empty input should return empty list."""
        results = score_batch({}, {})
        assert results == []

    def test_score_batch_with_custom_weights(self, sample_indicators, sample_inst_signals):
        """Custom weights should affect scoring."""
        code_to_ind = {"000001": sample_indicators}
        code_to_inst = {"000001": sample_inst_signals}
        w_default = DEFAULT_WEIGHTS
        w_custom = {"main_flow": 0.0, "trend": 1.0, "volume_price": 0.0, "sentiment": 0.0}

        results_def = score_batch(code_to_ind, code_to_inst, weights=w_default)
        results_cust = score_batch(code_to_ind, code_to_inst, weights=w_custom)

        # Same stock, different weights = different scores
        assert results_def[0].total_score != results_cust[0].total_score


# ---------------------------------------------------------------------------
# Test: Flask API endpoints (requires app context)
# ---------------------------------------------------------------------------

class TestScoringAPI:
    """Integration tests for Flask scoring API endpoints."""

    @pytest.fixture
    def client(self):
        """Create a test client for the Flask app."""
        try:
            from app import create_app
            app = create_app()
            app.config["TESTING"] = True
            with app.test_client() as client:
                yield client
        except ImportError as exc:
            pytest.skip(f"Cannot import app: {exc}")

    def test_api_score_strategies(self, client):
        """GET /api/score/strategies should return all strategies."""
        rv = client.get("/api/score/strategies")
        assert rv.status_code == 200, rv.data
        data = json.loads(rv.data)
        assert data["ok"] is True
        assert data["count"] == 4
        ids = [s["id"] for s in data["strategies"]]
        assert set(ids) == {"institutional", "momentum", "value", "technical"}

    def test_api_score_strategies_contains_weights(self, client):
        """Each strategy should have weights field."""
        rv = client.get("/api/score/strategies")
        data = json.loads(rv.data)
        for s in data["strategies"]:
            assert "weights" in s
            assert set(s["weights"].keys()) == {"main_flow", "trend", "volume_price", "sentiment"}

    def test_api_score_stock_requires_code(self, client):
        """POST /api/score/stock without code should return 400."""
        rv = client.post(
            "/api/score/stock",
            data=json.dumps({}),
            content_type="application/json",
        )
        assert rv.status_code == 400, rv.data
        data = json.loads(rv.data)
        assert "error" in data

    def test_api_score_stock_unknown_strategy(self, client):
        """POST /api/score/stock with unknown strategy should return 400."""
        rv = client.post(
            "/api/score/stock",
            data=json.dumps({"code": "000001", "strategy": "unknown_strategy"}),
            content_type="application/json",
        )
        assert rv.status_code == 400, rv.data
        data = json.loads(rv.data)
        assert "error" in data

    def test_api_score_stock_invalid_weights(self, client):
        """POST /api/score/stock with invalid weights should return 400."""
        rv = client.post(
            "/api/score/stock",
            data=json.dumps({
                "code": "000001",
                "weights": {"main_flow": -0.5},  # missing keys + negative
            }),
            content_type="application/json",
        )
        assert rv.status_code == 400, rv.data
        data = json.loads(rv.data)
        assert "error" in data

    def test_api_score_stock_unknown_code(self, client):
        """POST /api/score/stock with unknown code should return 404."""
        rv = client.post(
            "/api/score/stock",
            data=json.dumps({"code": "999999"}),
            content_type="application/json",
        )
        # May be 404 (no data) or 500 (data fetch fails) depending on env
        assert rv.status_code in (404, 500), rv.data

    def test_api_score_custom_requires_weights(self, client):
        """POST /api/score/custom without weights should return 400."""
        rv = client.post(
            "/api/score/custom",
            data=json.dumps({"codes": ["000001"]}),
            content_type="application/json",
        )
        assert rv.status_code == 400, rv.data
        data = json.loads(rv.data)
        assert "error" in data

    def test_api_score_custom_requires_codes(self, client):
        """POST /api/score/custom without codes should return 400."""
        rv = client.post(
            "/api/score/custom",
            data=json.dumps({"weights": {"main_flow": 0.4, "trend": 0.25,
                                         "volume_price": 0.2, "sentiment": 0.15}}),
            content_type="application/json",
        )
        assert rv.status_code == 400, rv.data

    def test_api_score_custom_too_many_codes(self, client):
        """POST /api/score/custom with >50 codes should return 400."""
        rv = client.post(
            "/api/score/custom",
            data=json.dumps({
                "codes": [f"{i:06d}" for i in range(100)],
                "weights": {"main_flow": 0.4, "trend": 0.25,
                            "volume_price": 0.2, "sentiment": 0.15},
            }),
            content_type="application/json",
        )
        assert rv.status_code == 400, rv.data

    def test_api_score_custom_valid_request(self, client):
        """POST /api/score/custom with valid weights should succeed or 404."""
        rv = client.post(
            "/api/score/custom",
            data=json.dumps({
                "codes": ["000001"],
                "weights": {"main_flow": 0.5, "trend": 0.3,
                            "volume_price": 0.1, "sentiment": 0.1},
                "strategy": "institutional",
            }),
            content_type="application/json",
        )
        # Either 200 (success) or 404 (no data for this stock in test env)
        assert rv.status_code in (200, 404), rv.data


# ---------------------------------------------------------------------------
# Test: CLI module
# ---------------------------------------------------------------------------

class TestScoreCLI:
    """Tests for score_cli module."""

    def test_cli_validate_weights_logic(self):
        """validate_weights in CLI should match score_presets."""
        from score_presets import validate_weights as vp
        # Valid
        raw = {"main_flow": 0.4, "trend": 0.25, "volume_price": 0.20, "sentiment": 0.15}
        vr = vp(raw)
        assert vr.valid is True
        assert abs(sum(vr.normalized.values()) - 1.0) < 1e-9

        # Invalid
        vr2 = vp({"main_flow": 0.5, "trend": 0.5})  # missing keys
        assert vr2.valid is False

    def test_parallel_fetch_handles_empty(self):
        """parallel_fetch should not crash on empty code list."""
        try:
            from score_cli import parallel_fetch
        except RuntimeError:
            pytest.skip("akshare not installed, cannot import CLI module")
        ind, inst, names = parallel_fetch([])
        assert ind == {}
        assert inst == {}
        assert names == {}


# ---------------------------------------------------------------------------
# Test: Strategy behavior
# ---------------------------------------------------------------------------

class TestStrategyBehavior:
    """Tests verifying that different strategies produce different results."""

    def test_different_strategies_give_different_scores(self, sample_indicators, sample_inst_signals):
        """Different strategies should score the same stock differently."""
        scores_by_strategy = {}
        for strategy_id in STRATEGIES.keys():
            weights = STRATEGIES[strategy_id]["weights"]
            result = score_stock(
                code="000001",
                name="Test",
                indicators=sample_indicators,
                inst_signals=sample_inst_signals,
                weights=weights,
            )
            scores_by_strategy[strategy_id] = result.total_score

        # At least momentum and value should differ significantly
        assert abs(scores_by_strategy["momentum"] - scores_by_strategy["value"]) > 1.0

    def test_technical_strategy_ignores_institutional(self, sample_indicators, sample_inst_signals):
        """Technical strategy should give same score regardless of inst signals."""
        w = STRATEGIES["technical"]["weights"]

        with_inst = score_stock(
            code="000001", name="Test",
            indicators=sample_indicators,
            inst_signals=sample_inst_signals,
            weights=w,
        )
        without_inst = score_stock(
            code="000001", name="Test",
            indicators=sample_indicators,
            inst_signals=None,
            weights=w,
        )

        # main_score should be 0 (since main_flow weight is 0)
        # but total might still differ slightly due to other factors
        # that use inst data... let me check the code
        # Actually _score_sentiment and _score_volume_price don't use inst
        # So total should be the same
        assert without_inst.main_score == 0.0
        # total score might differ only if inst was used elsewhere
        # In practice: without inst, main_score=0, weighted by 0=0, same total
        assert abs(with_inst.total_score - without_inst.total_score) < 0.01


# ---------------------------------------------------------------------------
# Run tests
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
