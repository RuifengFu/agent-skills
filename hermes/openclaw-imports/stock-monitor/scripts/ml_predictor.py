"""Machine Learning Prediction Module for China A-share Stock Monitoring.

This module provides ML-based stock direction prediction using historical K-line data
and technical indicators. It supports multiple model types and includes proper
train/test splits to avoid overfitting.

WARNING: Stock market prediction is inherently uncertain. Past performance does not
guarantee future results. This module is for educational and research purposes only.
Do not use predictions as the sole basis for investment decisions.

Model Types:
- ma_crossover: Simple moving average crossover trend continuation predictor
- logistic_regression: Binary classification using scikit-learn logistic regression
- random_forest: Ensemble classifier for complex pattern recognition
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

# Suppress sklearn convergence warnings during training
warnings.filterwarnings("ignore", category=FutureWarning)

try:
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import accuracy_score, precision_score, recall_score, classification_report
    _HAS_SKLEARN = True
except ImportError:
    _HAS_SKLEARN = False

from indicators import calculate_indicators


# =============================================================================
# Model Registry
# =============================================================================

MODEL_REGISTRY = {
    "ma_crossover": {
        "name": "MA Crossover Predictor",
        "type": "trend",
        "description": "Predicts based on moving average trend continuation. "
                       "Simple and interpretable, works best in trending markets.",
        "complexity": "low",
        "requires_sklearn": False,
    },
    "logistic_regression": {
        "name": "Logistic Regression",
        "type": "classification",
        "description": "Binary classification using logistic regression with L2 regularization. "
                       "Good baseline model that provides probability estimates.",
        "complexity": "low",
        "requires_sklearn": True,
    },
    "random_forest": {
        "name": "Random Forest Classifier",
        "type": "ensemble",
        "description": "Ensemble of decision trees for complex pattern recognition. "
                       "Handles non-linear relationships but may overfit on noisy data.",
        "complexity": "high",
        "requires_sklearn": True,
    },
}


def get_available_models() -> List[Dict[str, str]]:
    """Return list of available model types with descriptions."""
    return [
        {
            "name": info["name"],
            "type": model_type,
            "description": info["description"],
            "complexity": info["complexity"],
        }
        for model_type, info in MODEL_REGISTRY.items()
    ]


# =============================================================================
# Feature Engineering
# =============================================================================

def _safe_divide(a: float, b: float, fill: float = 0.0) -> float:
    """Safely divide, returning fill value if b is zero or NaN."""
    if b == 0 or np.isnan(b) or np.isnan(a):
        return fill
    return a / b


def extract_features(history_df: pd.DataFrame) -> pd.DataFrame:
    """Extract ML features from historical K-line data.

    Features include:
    - Price-based: returns, volatility, momentum
    - Technical indicator features: RSI, MACD, KDJ, BOLL
    - Volume features: volume ratio, volume momentum
    - Time features: day of week, month, quarter

    Args:
        history_df: DataFrame with OHLCV data from data_fetcher

    Returns:
        DataFrame with extracted features, including 'target' (1=up, 0=down)
        and 'target_direction' ('up' or 'down')
    """
    if history_df.empty or len(history_df) < 30:
        return pd.DataFrame()

    df = history_df.copy()
    if "date" in df.columns:
        df = df.sort_values("date").reset_index(drop=True)

    # Ensure numeric columns
    numeric_cols = ["open", "close", "high", "low", "volume", "amount",
                    "amplitude", "change_percent", "change_amount", "turnover_rate"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Calculate technical indicators
    df = calculate_indicators(df)

    features = pd.DataFrame(index=df.index)

    # ---- Price-based features ----

    # Returns at different horizons
    for lookback in [1, 5, 10, 20]:
        if len(df) > lookback:
            features[f"return_{lookback}d"] = df["close"].pct_change(lookback) * 100

    # Volatility (rolling std of returns)
    for window in [5, 10, 20]:
        if len(df) > window:
            ret = df["close"].pct_change() * 100
            features[f"volatility_{window}d"] = ret.rolling(window, min_periods=window).std()

    # Price momentum
    for window in [5, 10, 20]:
        if len(df) > window:
            features[f"momentum_{window}d"] = (
                df["close"] - df["close"].shift(window)
            ) / df["close"].shift(window).replace(0, np.nan) * 100

    # ---- Technical indicator features ----

    # RSI (14-day)
    features["rsi_14"] = df.get("RSI14", np.nan)

    # RSI change (momentum of RSI)
    features["rsi_change"] = df["RSI14"].diff() if "RSI14" in df.columns else np.nan

    # MACD histogram change
    if "MACD_HIST" in df.columns:
        features["macd_hist"] = df["MACD_HIST"]
        features["macd_hist_change"] = df["MACD_HIST"].diff()
        features["macd_hist_positive"] = (df["MACD_HIST"] > 0).astype(int)

    # MACD signal direction
    if "MACD_DIF" in df.columns and "MACD_DEA" in df.columns:
        features["macd_bullish"] = (df["MACD_DIF"] > df["MACD_DEA"]).astype(int)

    # KDJ position (J value normalized to 0-100)
    if "J" in df.columns:
        features["kdj_position"] = df["J"].clip(0, 100)
        features["kdj_change"] = df["J"].diff()

    # KDJ K>D crossover signal
    if all(col in df.columns for col in ["K", "D"]):
        features["kdj_k_above_d"] = (df["K"] > df["D"]).astype(int)

    # BOLL bandwidth (volatility measure)
    if all(col in df.columns for col in ["BOLL_UPPER", "BOLL_LOWER", "BOLL_MIDDLE"]):
        boll_mid = df["BOLL_MIDDLE"].replace(0, np.nan)
        features["boll_bandwidth"] = (df["BOLL_UPPER"] - df["BOLL_LOWER"]) / boll_mid * 100
        # Position within Bollinger Bands
        boll_range = df["BOLL_UPPER"] - df["BOLL_LOWER"].replace(0, np.nan)
        features["boll_position"] = (
            (df["close"] - df["BOLL_LOWER"]) / boll_range.replace(0, np.nan) * 100
        ).clip(0, 100)

    # MA cross features
    ma_cols = {"MA5": 5, "MA10": 10, "MA20": 20, "MA60": 60}
    for col, period in ma_cols.items():
        if col in df.columns:
            # MA as % of price
            features[f"{col}_pct"] = df[col] / df["close"].replace(0, np.nan) * 100 - 100

    # MA crossovers
    if "MA5" in df.columns and "MA10" in df.columns:
        features["ma5_ma10_diff"] = (df["MA5"] - df["MA10"]) / df["MA10"].replace(0, np.nan) * 100

    if "MA10" in df.columns and "MA20" in df.columns:
        features["ma10_ma20_diff"] = (df["MA10"] - df["MA20"]) / df["MA20"].replace(0, np.nan) * 100

    # Golden/Death cross signals
    if "MA5" in df.columns and "MA10" in df.columns:
        ma5_prev = df["MA5"].shift(1)
        ma10_prev = df["MA10"].shift(1)
        features["golden_cross"] = (
            (ma5_prev <= ma10_prev) & (df["MA5"] > df["MA10"])
        ).astype(int)
        features["death_cross"] = (
            (ma5_prev >= ma10_prev) & (df["MA5"] < df["MA10"])
        ).astype(int)

    # ---- Volume features ----

    features["volume_ratio"] = df.get("VOLUME_RATIO", np.nan)
    features["volume_change"] = df["volume"].pct_change() * 100 if "volume" in df.columns else np.nan

    # Volume momentum (volume change over 5 days)
    if "volume" in df.columns and len(df) > 5:
        features["volume_momentum"] = (
            df["volume"] - df["volume"].shift(5)
        ) / df["volume"].shift(5).replace(0, np.nan) * 100

    # ---- Time features ----

    if "date" in df.columns:
        features["day_of_week"] = pd.to_datetime(df["date"]).dt.dayofweek
        features["month"] = pd.to_datetime(df["date"]).dt.month
        features["quarter"] = pd.to_datetime(df["date"]).dt.quarter

    # ---- Target variable: next day direction ----

    # Next day's close vs current close
    features["next_return"] = df["close"].shift(-1) / df["close"].replace(0, np.nan) - 1
    features["target"] = (features["next_return"] > 0).astype(int)
    features["target_direction"] = features["target"].map({1: "up", 0: "down"})

    # Drop rows with all NaN features and the last row (no future data for target)
    valid_rows = features.dropna(how="all").index
    last_valid = valid_rows[-1] if len(valid_rows) > 0 else 0

    # Exclude the last row (no target available)
    features = features.loc[: last_valid - 1] if last_valid > 0 else features

    # Drop rows with too many NaN values (keep rows with at least 50% valid)
    min_valid = len(features.columns) // 2
    features = features.dropna(thresh=min_valid)

    # Final cleanup - replace inf with NaN
    features = features.replace([np.inf, -np.inf], np.nan)

    return features.reset_index(drop=True)


# =============================================================================
# Model Training
# =============================================================================

def _get_feature_columns(features_df: pd.DataFrame) -> List[str]:
    """Get feature column names, excluding target columns."""
    exclude = {"target", "target_direction", "next_return"}
    return [c for c in features_df.columns if c not in exclude]


def train_model(
    stock_code: str,
    history_df: pd.DataFrame,
    model_type: str,
    test_size: float = 0.2,
    random_state: int = 42,
) -> Dict[str, Any]:
    """Train an ML model on historical stock data.

    Args:
        stock_code: Stock identifier (e.g., "000001")
        history_df: Historical K-line DataFrame from data_fetcher
        model_type: One of "ma_crossover", "logistic_regression", "random_forest"
        test_size: Fraction of data to use for testing (default 0.2)
        random_state: Random seed for reproducibility

    Returns:
        Dictionary containing:
        - model_type: The model type used
        - train_samples: Number of training samples
        - test_samples: Number of test samples
        - train_accuracy: Training accuracy (0-100)
        - test_accuracy: Test accuracy (0-100)
        - feature_importance: Dict of feature importances (if available)
        - trained_model: The trained model object
        - scaler: Fitted StandardScaler (if used)
        - feature_columns: List of feature column names used
    """
    if model_type not in MODEL_REGISTRY:
        raise ValueError(f"Unsupported model type: {model_type}. "
                         f"Available: {list(MODEL_REGISTRY.keys())}")

    if MODEL_REGISTRY[model_type]["requires_sklearn"] and not _HAS_SKLEARN:
        return {
            "error": "scikit-learn is required for this model type. "
                     "Install with: pip install scikit-learn",
            "model_type": model_type,
        }

    # Extract features
    features_df = extract_features(history_df)

    if features_df.empty or len(features_df) < 30:
        return {
            "error": "Insufficient historical data for training. Need at least 30 valid rows.",
            "model_type": model_type,
            "train_samples": 0,
        }

    feature_cols = _get_feature_columns(features_df)

    # Remove rows with NaN in features or target
    valid_mask = features_df[feature_cols + ["target"]].notna().all(axis=1)
    valid_df = features_df[valid_mask].copy()

    if len(valid_df) < 20:
        return {
            "error": "Not enough valid samples after feature extraction.",
            "model_type": model_type,
            "train_samples": len(valid_df),
        }

    X = valid_df[feature_cols].values
    y = valid_df["target"].values

    # Train/test split (time-based: use earlier data for training)
    split_idx = int(len(X) * (1 - test_size))
    X_train, X_test = X[:split_idx], X[split_idx:]
    y_train, y_test = y[:split_idx], y[split_idx:]

    if len(X_train) < 10 or len(X_test) < 5:
        return {
            "error": "Split resulted in too few samples.",
            "model_type": model_type,
            "train_samples": len(X_train),
            "test_samples": len(X_test),
        }

    # Train model
    trained_model = None
    feature_importance = {}
    train_accuracy = 0.0
    test_accuracy = 0.0
    coefficients = {}
    scaler = None

    if model_type == "ma_crossover":
        # Simple rule-based MA crossover predictor
        # Not trained, just evaluate on historical data
        train_preds = (valid_df["golden_cross"].values[:split_idx] == 1).astype(int)
        test_preds = (valid_df["golden_cross"].values[split_idx:] == 1).astype(int)
        # Simple accuracy without sklearn dependency
        train_accuracy = float(np.mean(y_train == train_preds)) * 100
        test_accuracy = float(np.mean(y_test == test_preds)) * 100

        # For MA crossover, we use historical performance as "feature importance"
        feature_importance = {
            "golden_cross": float(np.mean(valid_df["golden_cross"].values == y)),
            "death_cross": float(np.mean(valid_df["death_cross"].values != y)),
        }
        trained_model = None

    elif model_type == "logistic_regression":
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)

        model = LogisticRegression(
            C=1.0,
            penalty="l2",
            solver="lbfgs",
            max_iter=1000,
            random_state=random_state,
        )
        model.fit(X_train_scaled, y_train)

        train_preds = model.predict(X_train_scaled)
        test_preds = model.predict(X_test_scaled)

        train_accuracy = accuracy_score(y_train, train_preds) * 100
        test_accuracy = accuracy_score(y_test, test_preds) * 100

        # Feature importance via coefficients
        coef = model.coef_[0]
        coefficients = {col: float(c) for col, c in zip(feature_cols, coef)}
        feature_importance = {
            col: abs(float(c)) for col, c in zip(feature_cols, coef)
        }

        trained_model = model

    elif model_type == "random_forest":
        model = RandomForestClassifier(
            n_estimators=100,
            max_depth=5,
            min_samples_split=5,
            min_samples_leaf=2,
            random_state=random_state,
            n_jobs=-1,
        )
        model.fit(X_train, y_train)

        train_preds = model.predict(X_train)
        test_preds = model.predict(X_test)

        train_accuracy = accuracy_score(y_train, train_preds) * 100
        test_accuracy = accuracy_score(y_test, test_preds) * 100

        # Feature importance
        importances = model.feature_importances_
        feature_importance = {
            col: float(imp) for col, imp in zip(feature_cols, importances)
        }

        trained_model = model

    return {
        "model_type": model_type,
        "stock_code": stock_code,
        "train_samples": len(X_train),
        "test_samples": len(X_test),
        "train_accuracy": round(train_accuracy, 2),
        "test_accuracy": round(test_accuracy, 2),
        "feature_importance": dict(
            sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)[:10]
        ),
        "trained_model": trained_model,
        "scaler": scaler,
        "feature_columns": feature_cols,
        "coefficients": coefficients if coefficients else None,
        "training_timestamp": datetime.now().isoformat(timespec="seconds"),
    }


# =============================================================================
# Prediction
# =============================================================================

# Global model cache for persistence across API calls
_model_cache: Dict[str, Dict[str, Any]] = {}


def predict_next_day(
    stock_code: str,
    history_df: pd.DataFrame,
    model_type: str,
    force_retrain: bool = False,
) -> Dict[str, Any]:
    """Predict next day's price direction.

    Args:
        stock_code: Stock identifier
        history_df: Historical K-line DataFrame (latest at bottom)
        model_type: One of "ma_crossover", "logistic_regression", "random_forest"
        force_retrain: If True, retrain model even if cached

    Returns:
        Dictionary containing:
        - code: Stock code
        - model_type: Model used
        - prediction: 1 (up) or 0 (down)
        - direction: "up" or "down"
        - probability: Probability of predicted class (0-1)
        - confidence: "low", "medium", or "high"
        - features_used: Number of features
        - model_metrics: Training metrics if available
        - risk_warning: Disclaimer text
    """
    if model_type not in MODEL_REGISTRY:
        raise ValueError(f"Unsupported model type: {model_type}")

    if MODEL_REGISTRY[model_type]["requires_sklearn"] and not _HAS_SKLEARN:
        return {
            "error": "scikit-learn is required for this model type.",
            "code": stock_code,
            "model_type": model_type,
        }

    # Check cache
    cache_key = f"{stock_code}_{model_type}"
    if cache_key in _model_cache and not force_retrain:
        cached = _model_cache[cache_key]
        model_data = cached
    else:
        # Train fresh model
        model_data = train_model(stock_code, history_df, model_type)
        if "error" in model_data:
            return model_data
        _model_cache[cache_key] = model_data

    # Extract features for the latest row
    features_df = extract_features(history_df)

    if features_df.empty:
        return {
            "error": "Cannot extract features from historical data.",
            "code": stock_code,
            "model_type": model_type,
        }

    # Use the last valid row for prediction
    last_row = features_df.iloc[-1]
    feature_cols = _get_feature_columns(features_df)

    # Get the latest values
    X_latest = last_row[feature_cols].values.reshape(1, -1)

    # Handle NaN values - fill with 0 for prediction
    X_latest = np.nan_to_num(X_latest, nan=0.0)

    prediction = 0
    probability = 0.5
    confidence = "low"

    if model_type == "ma_crossover":
        # MA crossover signal
        golden_cross = int(last_row.get("golden_cross", 0))
        death_cross = int(last_row.get("death_cross", 0))

        if golden_cross:
            prediction = 1
            probability = 0.55
            confidence = "medium"
        elif death_cross:
            prediction = 0
            probability = 0.55
            confidence = "medium"
        else:
            # No signal - predict based on recent trend
            ret_5d = float(last_row.get("return_5d", 0))
            if ret_5d > 1:
                prediction = 1
                probability = 0.52
            else:
                prediction = 0
                probability = 0.52
            confidence = "low"

    elif model_type in ("logistic_regression", "random_forest"):
        scaler = model_data.get("scaler")
        model = model_data.get("trained_model")

        if model is None or scaler is None:
            return {
                "error": "Model not properly trained or cached.",
                "code": stock_code,
                "model_type": model_type,
            }

        X_scaled = scaler.transform(X_latest)
        prediction = int(model.predict(X_scaled)[0])
        proba = model.predict_proba(X_scaled)[0]
        probability = float(proba[prediction])

        # Confidence based on probability margin
        margin = abs(proba[0] - proba[1])
        if margin > 0.3:
            confidence = "high"
        elif margin > 0.15:
            confidence = "medium"
        else:
            confidence = "low"

    direction = "up" if prediction == 1 else "down"

    return {
        "code": stock_code,
        "model_type": model_type,
        "prediction": prediction,
        "direction": direction,
        "probability": round(probability, 4),
        "confidence": confidence,
        "features_used": len(feature_cols),
        "model_metrics": {
            "train_accuracy": model_data.get("train_accuracy"),
            "test_accuracy": model_data.get("test_accuracy"),
            "train_samples": model_data.get("train_samples"),
            "test_samples": model_data.get("test_samples"),
        },
        "feature_importance": model_data.get("feature_importance", {}),
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "risk_warning": (
            "This prediction is based on historical data patterns and technical "
            "indicators. Stock market prediction is inherently uncertain. "
            "Past performance does not guarantee future results. "
            "Do not use this prediction as the sole basis for investment decisions."
        ),
    }


# =============================================================================
# Backtesting
# =============================================================================

def backtest_prediction(
    history_df: pd.DataFrame,
    model_type: str,
    days: int = 60,
) -> Dict[str, Any]:
    """Backtest prediction accuracy over a historical period.

    Args:
        history_df: Historical K-line DataFrame
        model_type: Model type to backtest
        days: Number of recent days to use for backtesting

    Returns:
        Dictionary containing:
        - model_type: Model used
        - total_predictions: Number of predictions made
        - correct_predictions: Number of correct predictions
        - accuracy: Overall accuracy percentage
        - precision: Precision for up predictions
        - recall: Recall for up predictions
        - avg_probability: Average predicted probability
        - details: List of individual predictions
    """
    if history_df.empty or len(history_df) < 60:
        return {
            "error": "Insufficient data for backtesting. Need at least 60 days.",
            "model_type": model_type,
            "total_predictions": 0,
        }

    # Use the specified number of days
    test_df = history_df.tail(days).copy()

    # Extract features
    features_df = extract_features(test_df)

    if features_df.empty:
        return {
            "error": "Cannot extract features from historical data.",
            "model_type": model_type,
            "total_predictions": 0,
        }

    feature_cols = _get_feature_columns(features_df)

    # Get valid rows with targets
    valid_mask = features_df[feature_cols + ["target"]].notna().all(axis=1)
    valid_df = features_df[valid_mask].copy()

    if len(valid_df) < 10:
        return {
            "error": "Not enough valid samples for backtesting.",
            "model_type": model_type,
            "total_predictions": len(valid_df),
        }

    X = valid_df[feature_cols].values
    y_true = valid_df["target"].values

    # Use rolling window approach for fair backtesting
    # Train on all data before each prediction point
    predictions = []
    probabilities = []
    details = []

    min_train_window = 30  # Minimum training samples needed

    for i in range(min_train_window, len(valid_df)):
        # Use data up to i-1 for training
        train_end = i
        X_train = X[:train_end]
        y_train = y_true[:train_end]
        X_test = X[i].reshape(1, -1)
        y_actual = y_true[i]

        # Handle NaN in X_test
        X_test = np.nan_to_num(X_test, nan=0.0)

        pred = 0
        prob = 0.5

        if model_type == "ma_crossover":
            golden_cross = int(valid_df.iloc[i].get("golden_cross", 0))
            death_cross = int(valid_df.iloc[i].get("death_cross", 0))

            if golden_cross:
                pred = 1
                prob = 0.55
            elif death_cross:
                pred = 0
                prob = 0.55
            else:
                ret_5d = float(valid_df.iloc[i].get("return_5d", 0))
                pred = 1 if ret_5d > 1 else 0
                prob = 0.52

        elif model_type in ("logistic_regression", "random_forest"):
            if not _HAS_SKLEARN:
                continue

            try:
                scaler = StandardScaler()
                X_train_scaled = scaler.fit_transform(X_train)
                X_test_scaled = scaler.transform(X_test)

                if model_type == "logistic_regression":
                    model = LogisticRegression(
                        C=1.0, penalty="l2", solver="lbfgs",
                        max_iter=500, random_state=42
                    )
                else:
                    model = RandomForestClassifier(
                        n_estimators=50, max_depth=4,
                        min_samples_split=5, random_state=42, n_jobs=-1
                    )

                model.fit(X_train_scaled, y_train)
                pred = int(model.predict(X_test_scaled)[0])
                proba = model.predict_proba(X_test_scaled)[0]
                prob = float(proba[pred])

            except Exception:
                # Skip problematic predictions
                continue

        predictions.append(pred)
        probabilities.append(prob)
        correct = int(pred == y_actual)
        details.append({
            "index": int(valid_df.index[i]),
            "predicted": pred,
            "actual": int(y_actual),
            "correct": correct,
            "probability": round(prob, 4),
            "direction": "up" if pred == 1 else "down",
        })

    if not predictions:
        return {
            "error": "No valid predictions generated during backtest.",
            "model_type": model_type,
            "total_predictions": 0,
        }

    predictions = np.array(predictions)
    y_true_aligned = y_true[min_train_window:min_train_window + len(predictions)]

    total = len(predictions)
    correct = int(np.sum(predictions == y_true_aligned))
    accuracy = (correct / total * 100) if total > 0 else 0.0

    # Precision and recall for "up" class (class 1)
    if _HAS_SKLEARN:
        precision = precision_score(y_true_aligned, predictions, zero_division=0) * 100
        recall = recall_score(y_true_aligned, predictions, zero_division=0) * 100
    else:
        # Simple numpy-based precision/recall without sklearn
        tp = int(np.sum((predictions == 1) & (y_true_aligned == 1)))
        fp = int(np.sum((predictions == 1) & (y_true_aligned == 0)))
        fn = int(np.sum((predictions == 0) & (y_true_aligned == 1)))
        precision = (tp / (tp + fp) * 100) if (tp + fp) > 0 else 0.0
        recall = (tp / (tp + fn) * 100) if (tp + fn) > 0 else 0.0

    return {
        "model_type": model_type,
        "total_predictions": total,
        "correct_predictions": correct,
        "accuracy": round(accuracy, 2),
        "precision": round(precision, 2),
        "recall": round(recall, 2),
        "avg_probability": round(float(np.mean(probabilities)), 4),
        "probability_calibration": round(
            abs(float(np.mean(probabilities)) - float(np.mean(y_true_aligned))) * 100, 2
        ),
        "up_predictions": int(np.sum(predictions == 1)),
        "down_predictions": int(np.sum(predictions == 0)),
        "up_actual": int(np.sum(y_true_aligned == 1)),
        "down_actual": int(np.sum(y_true_aligned == 0)),
        "details": details[:20],  # Limit details to first 20
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "risk_warning": (
            "Backtested results may be subject to overfitting and look-ahead bias. "
            "Actual trading performance may differ significantly."
        ),
    }


# =============================================================================
# API-Ready Dataclasses
# =============================================================================

@dataclass
class PredictionResult:
    """Structured prediction result for API responses."""
    code: str
    model_type: str
    prediction: int
    direction: str
    probability: float
    confidence: str
    model_metrics: Dict[str, Any]
    risk_warning: str
    timestamp: str


@dataclass
class BacktestReport:
    """Structured backtest report for API responses."""
    model_type: str
    total_predictions: int
    correct_predictions: int
    accuracy: float
    precision: float
    recall: float
    details: List[Dict[str, Any]]
    risk_warning: str
    timestamp: str


# =============================================================================
# CLI Support
# =============================================================================

def main():
    """CLI entry point for quick testing."""
    import sys
    import argparse

    parser = argparse.ArgumentParser(description="ML Stock Prediction")
    parser.add_argument("command", choices=["list", "predict", "backtest"],
                        help="Command to run")
    parser.add_argument("--code", help="Stock code")
    parser.add_argument("--model", default="logistic_regression",
                        choices=list(MODEL_REGISTRY.keys()),
                        help="Model type")
    parser.add_argument("--days", type=int, default=60,
                        help="Days of history to use")

    args = parser.parse_args()

    if args.command == "list":
        print("Available models:")
        for m in get_available_models():
            print(f"  {m['type']}: {m['name']}")
            print(f"    {m['description']}")
            print()

    elif args.command == "predict":
        if not args.code:
            print("Error: --code required")
            sys.exit(1)

        # Try to fetch data
        try:
            from data_fetcher import get_stock_history
            history = get_stock_history(args.code, days=120)
        except Exception as e:
            print(f"Error fetching data: {e}")
            sys.exit(1)

        if history.empty:
            print(f"No data for {args.code}")
            sys.exit(1)

        result = predict_next_day(args.code, history, args.model)
        print(f"\nPrediction for {args.code} using {args.model}:")
        print(f"  Direction: {result.get('direction', 'N/A')}")
        print(f"  Probability: {result.get('probability', 0):.2%}")
        print(f"  Confidence: {result.get('confidence', 'N/A')}")
        if 'risk_warning' in result:
            print(f"\n⚠️  {result['risk_warning']}")

    elif args.command == "backtest":
        if not args.code:
            print("Error: --code required")
            sys.exit(1)

        try:
            from data_fetcher import get_stock_history
            history = get_stock_history(args.code, days=120)
        except Exception as e:
            print(f"Error fetching data: {e}")
            sys.exit(1)

        if history.empty:
            print(f"No data for {args.code}")
            sys.exit(1)

        result = backtest_prediction(history, args.model, days=args.days)
        print(f"\nBacktest for {args.code} using {args.model} ({args.days} days):")
        print(f"  Total predictions: {result.get('total_predictions', 0)}")
        print(f"  Accuracy: {result.get('accuracy', 0):.2f}%")
        print(f"  Precision: {result.get('precision', 0):.2f}%")
        print(f"  Recall: {result.get('recall', 0):.2f}%")
        if 'risk_warning' in result:
            print(f"\n⚠️  {result['risk_warning']}")


if __name__ == "__main__":
    main()
