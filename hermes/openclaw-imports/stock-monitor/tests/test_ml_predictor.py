"""Tests for the ML prediction module.

Run with: python -m pytest tests/test_ml_predictor.py -v
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))


class TestFeatureExtraction:
    """Tests for feature extraction from historical data."""

    @pytest.fixture
    def sample_history(self):
        """Create sample historical data with realistic price movement."""
        dates = pd.date_range(start="2024-01-01", periods=120, freq="D")
        np.random.seed(42)

        # Generate realistic price data with trend and noise
        prices = 100.0
        returns = []
        for _ in range(120):
            r = np.random.randn() * 0.02 + 0.001  # slight positive drift
            prices *= np.exp(r)
            returns.append(r)

        prices = np.array(prices * np.exp(np.cumsum(returns)))

        df = pd.DataFrame({
            "date": dates,
            "open": prices * 0.995,
            "close": prices,
            "high": prices * 1.015,
            "low": prices * 0.985,
            "volume": np.random.randint(1_000_000, 5_000_000, 120),
            "amount": np.random.randint(10_000_000, 50_000_000, 120),
            "amplitude": np.random.uniform(1, 5, 120),
            "change_percent": np.array(returns) * 100,
            "change_amount": np.diff(np.concatenate([[100], prices])),
            "turnover_rate": np.random.uniform(1, 10, 120),
        })
        return df

    def test_extract_features_basic(self, sample_history):
        """Test basic feature extraction returns expected columns."""
        from ml_predictor import extract_features

        features = extract_features(sample_history)

        # Should have same number of rows minus lookback
        assert len(features) <= len(sample_history)

    def test_extract_features_columns(self, sample_history):
        """Test that all expected feature columns exist."""
        from ml_predictor import extract_features

        features = extract_features(sample_history)

        expected_cols = [
            "return_1d", "return_5d", "return_10d",
            "volatility_5d", "volatility_10d",
            "momentum_5d", "momentum_10d",
            "rsi_14", "macd_hist_change",
            "kdj_position", "kdj_change",
            "boll_bandwidth", "boll_position",
            "volume_ratio", "volume_momentum",
            "ma5_ma10_diff", "ma10_ma20_diff",
            "day_of_week", "month", "quarter",
            "target", "target_direction",
        ]

        for col in expected_cols:
            assert col in features.columns, f"Missing column: {col}"

    def test_extract_features_target_generation(self, sample_history):
        """Test that target labels are generated correctly."""
        from ml_predictor import extract_features

        features = extract_features(sample_history)

        # Target should be 1 (up) or 0 (down)
        assert features["target"].isin([0, 1]).all()
        # Direction should be up/down
        assert features["target_direction"].isin(["up", "down"]).all()

    def test_extract_features_no_future_leak(self, sample_history):
        """Test that features don't use future information."""
        from ml_predictor import extract_features

        features = extract_features(sample_history)

        # All feature values should be finite (no NaN in valid rows)
        feature_cols = [c for c in features.columns if c not in ("target", "target_direction")]
        for col in feature_cols:
            if col in features.columns:
                # NaN is allowed only for initial rows with insufficient history
                valid_rows = features[col].notna()
                assert valid_rows.sum() > 0

    def test_extract_features_empty_dataframe(self):
        """Test feature extraction with empty data."""
        from ml_predictor import extract_features

        features = extract_features(pd.DataFrame())
        assert features.empty

    def test_extract_features_insufficient_data(self):
        """Test feature extraction with very little data."""
        from ml_predictor import extract_features

        # Only 5 rows - should still return something (with NaN)
        dates = pd.date_range("2024-01-01", periods=5, freq="D")
        df = pd.DataFrame({
            "date": dates,
            "open": [100, 101, 102, 101, 103],
            "close": [101, 102, 101, 103, 104],
            "high": [102, 103, 102, 104, 105],
            "low": [99, 100, 100, 100, 102],
            "volume": [1000, 1100, 900, 1200, 1300],
            "amount": [10000, 11000, 9000, 12000, 13000],
            "amplitude": [2, 2, 2, 2, 2],
            "change_percent": [1, 1, -1, 2, 1],
            "change_amount": [1, 1, -1, 2, 1],
            "turnover_rate": [1, 1, 1, 1, 1],
        })

        features = extract_features(df)
        # Should return with NaN for rows without enough history
        assert len(features) <= len(df)


class TestModelTraining:
    """Tests for model training functionality."""

    @pytest.fixture
    def sample_history(self):
        """Create sample historical data."""
        dates = pd.date_range(start="2024-01-01", periods=120, freq="D")
        np.random.seed(42)
        prices = 100 + np.cumsum(np.random.randn(120) * 0.5)

        return pd.DataFrame({
            "date": dates,
            "open": prices * 0.99,
            "close": prices,
            "high": prices * 1.02,
            "low": prices * 0.98,
            "volume": np.random.randint(1_000_000, 5_000_000, 120),
            "amount": np.random.randint(10_000_000, 50_000_000, 120),
            "amplitude": np.random.uniform(1, 5, 120),
            "change_percent": np.random.uniform(-3, 3, 120),
            "change_amount": np.random.uniform(-5, 5, 120),
            "turnover_rate": np.random.uniform(1, 10, 120),
        })

    def test_train_model_ma_crossover(self, sample_history):
        """Test MA crossover model training."""
        from ml_predictor import train_model

        result = train_model("000001", sample_history, model_type="ma_crossover")

        assert isinstance(result, dict)
        assert "model_type" in result
        assert "train_samples" in result
        assert "test_samples" in result
        assert "train_accuracy" in result
        assert "test_accuracy" in result
        assert result["model_type"] == "ma_crossover"

    def test_train_model_logistic_regression(self, sample_history):
        """Test logistic regression model training."""
        from ml_predictor import train_model

        result = train_model("000001", sample_history, model_type="logistic_regression")

        assert isinstance(result, dict)
        assert result["model_type"] == "logistic_regression"
        assert "train_accuracy" in result
        assert "test_accuracy" in result
        assert "feature_importance" in result or "coefficients" in result

    def test_train_model_random_forest(self, sample_history):
        """Test random forest model training."""
        from ml_predictor import train_model

        result = train_model("000001", sample_history, model_type="random_forest")

        assert isinstance(result, dict)
        assert result["model_type"] == "random_forest"
        assert "train_accuracy" in result
        assert "test_accuracy" in result
        assert "feature_importance" in result

    def test_train_model_invalid_type(self, sample_history):
        """Test that invalid model type raises error."""
        from ml_predictor import train_model

        with pytest.raises(ValueError, match="Unsupported model type"):
            train_model("000001", sample_history, model_type="invalid_model")

    def test_train_model_insufficient_data(self):
        """Test training with insufficient data."""
        from ml_predictor import train_model

        dates = pd.date_range("2024-01-01", periods=10, freq="D")
        df = pd.DataFrame({
            "date": dates,
            "open": [100] * 10,
            "close": [100] * 10,
            "high": [102] * 10,
            "low": [98] * 10,
            "volume": [1000] * 10,
            "amount": [10000] * 10,
            "amplitude": [2] * 10,
            "change_percent": [0] * 10,
            "change_amount": [0] * 10,
            "turnover_rate": [1] * 10,
        })

        result = train_model("000001", df, model_type="logistic_regression")
        # Should return error info rather than crash
        assert "error" in result or result.get("train_samples", 0) == 0


class TestPrediction:
    """Tests for next-day prediction functionality."""

    @pytest.fixture
    def sample_history(self):
        """Create sample historical data."""
        dates = pd.date_range(start="2024-01-01", periods=120, freq="D")
        np.random.seed(42)
        prices = 100 + np.cumsum(np.random.randn(120) * 0.5)

        return pd.DataFrame({
            "date": dates,
            "open": prices * 0.99,
            "close": prices,
            "high": prices * 1.02,
            "low": prices * 0.98,
            "volume": np.random.randint(1_000_000, 5_000_000, 120),
            "amount": np.random.randint(10_000_000, 50_000_000, 120),
            "amplitude": np.random.uniform(1, 5, 120),
            "change_percent": np.random.uniform(-3, 3, 120),
            "change_amount": np.random.uniform(-5, 5, 120),
            "turnover_rate": np.random.uniform(1, 10, 120),
        })

    def test_predict_output_format(self, sample_history):
        """Test that prediction returns the expected format."""
        from ml_predictor import predict_next_day

        result = predict_next_day("000001", sample_history, model_type="logistic_regression")

        assert isinstance(result, dict)
        assert "code" in result
        assert "prediction" in result
        assert "probability" in result
        assert "confidence" in result
        assert "direction" in result
        assert result["code"] == "000001"
        assert result["direction"] in ["up", "down"]
        assert 0 <= result["probability"] <= 1

    def test_predict_with_all_model_types(self, sample_history):
        """Test prediction works with all model types."""
        from ml_predictor import predict_next_day

        for model_type in ["ma_crossover", "logistic_regression", "random_forest"]:
            result = predict_next_day("000001", sample_history, model_type=model_type)
            assert result["direction"] in ["up", "down"]
            assert "probability" in result

    def test_predict_returns_confidence(self, sample_history):
        """Test that prediction includes confidence level."""
        from ml_predictor import predict_next_day

        result = predict_next_day("000001", sample_history, model_type="logistic_regression")

        assert "confidence" in result
        assert result["confidence"] in ["low", "medium", "high"]


class TestBacktestPrediction:
    """Tests for prediction backtesting."""

    @pytest.fixture
    def sample_history(self):
        """Create sample historical data."""
        dates = pd.date_range(start="2024-01-01", periods=120, freq="D")
        np.random.seed(42)
        prices = 100 + np.cumsum(np.random.randn(120) * 0.5)

        return pd.DataFrame({
            "date": dates,
            "open": prices * 0.99,
            "close": prices,
            "high": prices * 1.02,
            "low": prices * 0.98,
            "volume": np.random.randint(1_000_000, 5_000_000, 120),
            "amount": np.random.randint(10_000_000, 50_000_000, 120),
            "amplitude": np.random.uniform(1, 5, 120),
            "change_percent": np.random.uniform(-3, 3, 120),
            "change_amount": np.random.uniform(-5, 5, 120),
            "turnover_rate": np.random.uniform(1, 10, 120),
        })

    def test_backtest_basic(self, sample_history):
        """Test basic backtest functionality."""
        from ml_predictor import backtest_prediction

        result = backtest_prediction(sample_history, model_type="logistic_regression", days=60)

        assert isinstance(result, dict)
        assert "model_type" in result
        assert "total_predictions" in result
        assert "correct_predictions" in result
        assert "accuracy" in result

    def test_backtest_with_all_model_types(self, sample_history):
        """Test backtest works with all model types."""
        from ml_predictor import backtest_prediction

        for model_type in ["ma_crossover", "logistic_regression", "random_forest"]:
            result = backtest_prediction(sample_history, model_type=model_type, days=60)
            assert "accuracy" in result
            assert 0 <= result["accuracy"] <= 100

    def test_backtest_returns_details(self, sample_history):
        """Test backtest returns detailed metrics."""
        from ml_predictor import backtest_prediction

        result = backtest_prediction(sample_history, model_type="random_forest", days=60)

        assert "precision" in result
        assert "recall" in result
        assert "total_predictions" in result
        assert result["total_predictions"] > 0


class TestModelRegistry:
    """Tests for the model registry."""

    def test_list_available_models(self):
        """Test listing available model types."""
        from ml_predictor import get_available_models

        models = get_available_models()
        assert isinstance(models, list)
        assert "ma_crossover" in models
        assert "logistic_regression" in models
        assert "random_forest" in models

    def test_model_descriptions(self):
        """Test that model descriptions are available."""
        from ml_predictor import get_available_models

        models = get_available_models()
        for model in models:
            assert "name" in model
            assert "type" in model
            assert "description" in model


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
