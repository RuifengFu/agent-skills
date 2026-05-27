# ML Prediction Module

> **⚠️ Risk Warning**: Stock market prediction is inherently uncertain. This module uses historical data patterns and technical indicators for directional prediction. **Past performance does not guarantee future results.** This tool is for educational and research purposes only. Do not use predictions as the sole basis for investment decisions. Always consult with qualified financial advisors before making investment decisions.

## Overview

The ML Prediction Module (`scripts/ml_predictor.py`) provides machine learning-based stock direction prediction for China A-share stocks. It uses historical K-line data and technical indicators to predict whether the next day's close will be higher or lower than today's close.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    ML Prediction Module                     │
├─────────────────────────────────────────────────────────────┤
│  Feature Engineering                                         │
│  ├── Price-based (returns, volatility, momentum)             │
│  ├── Technical (RSI, MACD, KDJ, BOLL)                        │
│  ├── Volume (ratio, momentum)                                 │
│  └── Time (day of week, month, quarter)                      │
├─────────────────────────────────────────────────────────────┤
│  Models                                                      │
│  ├── MA Crossover (rule-based, no sklearn)                  │
│  ├── Logistic Regression (binary classification)             │
│  └── Random Forest (ensemble classifier)                    │
├─────────────────────────────────────────────────────────────┤
│  Outputs                                                     │
│  ├── Next-day direction prediction + probability            │
│  ├── Backtest accuracy reports                              │
│  └── Feature importance analysis                            │
└─────────────────────────────────────────────────────────────┘
```

## Model Types

### 1. MA Crossover Predictor (Simple, No sklearn)

**Type**: Rule-based trend continuation

**Logic**:
- **Golden Cross** (MA5 crosses above MA10) → Predict UP
- **Death Cross** (MA5 crosses below MA10) → Predict DOWN
- No signal → Predict based on 5-day momentum

**Best for**: Trending markets, quick baseline testing

**Pros**: 
- Interpretable, no training required
- Works without scikit-learn

**Cons**:
- Limited predictive power
- Lags in volatile markets

### 2. Logistic Regression

**Type**: Binary classification with probability estimation

**Features used**: All extracted features (30+), scaled with StandardScaler

**Parameters**:
- C=1.0 (L2 regularization strength)
- penalty="l2"
- solver="lbfgs"
- max_iter=1000

**Best for**: Baseline model, probability-calibrated predictions

**Pros**:
- Provides probability estimates
- Less prone to overfitting than complex models
- Interpretable coefficients

**Cons**:
- Assumes linear decision boundary
- May miss non-linear patterns

### 3. Random Forest Classifier

**Type**: Ensemble of decision trees

**Parameters**:
- n_estimators=100
- max_depth=5
- min_samples_split=5
- min_samples_leaf=2

**Best for**: Complex pattern recognition, feature importance analysis

**Pros**:
- Handles non-linear relationships
- Provides feature importance rankings
- Robust to outliers

**Cons**:
- May overfit on noisy financial data
- Less interpretable than logistic regression

## Feature Engineering

### Price-Based Features

| Feature | Description |
|---------|-------------|
| `return_1d` | 1-day return (%) |
| `return_5d` | 5-day return (%) |
| `return_10d` | 10-day return (%) |
| `return_20d` | 20-day return (%) |
| `volatility_5d` | 5-day rolling std of returns |
| `volatility_10d` | 10-day rolling std of returns |
| `volatility_20d` | 20-day rolling std of returns |
| `momentum_5d` | 5-day price momentum (%) |
| `momentum_10d` | 10-day price momentum (%) |
| `momentum_20d` | 20-day price momentum (%) |

### Technical Indicator Features

| Feature | Description |
|---------|-------------|
| `rsi_14` | 14-day RSI value |
| `rsi_change` | 1-day change in RSI |
| `macd_hist` | MACD histogram value |
| `macd_hist_change` | 1-day change in MACD histogram |
| `macd_hist_positive` | 1 if histogram > 0 |
| `macd_bullish` | 1 if DIF > DEA |
| `kdj_position` | KDJ J value clipped to 0-100 |
| `kdj_change` | 1-day change in J value |
| `kdj_k_above_d` | 1 if K > D |
| `boll_bandwidth` | Bollinger bandwidth (%) |
| `boll_position` | Price position within BOLL (%) |
| `ma5_pct`, `ma10_pct`, `ma20_pct`, `ma60_pct` | MA as % above/below price |
| `ma5_ma10_diff` | MA5-MA10 spread (%) |
| `ma10_ma20_diff` | MA10-MA20 spread (%) |
| `golden_cross` | 1 if MA5 crossed above MA10 |
| `death_cross` | 1 if MA5 crossed below MA10 |

### Volume Features

| Feature | Description |
|---------|-------------|
| `volume_ratio` | Current volume / 5-day avg volume |
| `volume_change` | 1-day volume change (%) |
| `volume_momentum` | 5-day volume momentum (%) |

### Time Features

| Feature | Description |
|---------|-------------|
| `day_of_week` | 0=Monday, 6=Sunday |
| `month` | 1-12 |
| `quarter` | 1-4 |

### Target Variable

| Feature | Description |
|---------|-------------|
| `target` | 1 if next day's close > today's close, else 0 |
| `target_direction` | "up" or "down" |

## API Endpoints

### POST /api/ml/train

Train an ML model for a specific stock.

**Request Body**:
```json
{
  "code": "000001",
  "model_type": "logistic_regression",
  "test_size": 0.2
}
```

**Response**:
```json
{
  "ok": true,
  "result": {
    "model_type": "logistic_regression",
    "stock_code": "000001",
    "train_samples": 80,
    "test_samples": 20,
    "train_accuracy": 58.75,
    "test_accuracy": 55.00,
    "feature_importance": {
      "return_5d": 0.152,
      "volume_ratio": 0.098,
      "rsi_14": 0.087
    },
    "training_timestamp": "2024-01-15T10:30:00"
  }
}
```

### POST /api/ml/predict

Get next-day prediction for a stock.

**Request Body**:
```json
{
  "code": "000001",
  "model_type": "logistic_regression",
  "force_retrain": false
}
```

**Response**:
```json
{
  "ok": true,
  "result": {
    "code": "000001",
    "model_type": "logistic_regression",
    "prediction": 1,
    "direction": "up",
    "probability": 0.6234,
    "confidence": "medium",
    "features_used": 35,
    "model_metrics": {
      "train_accuracy": 58.75,
      "test_accuracy": 55.00
    },
    "risk_warning": "This prediction is based on historical..."
  }
}
```

### GET /api/ml/backtest

Backtest prediction accuracy over historical period.

**Query Parameters**:
- `code`: Stock code
- `model_type`: Model type (default: logistic_regression)
- `days`: Number of days to backtest (default: 60)

**Response**:
```json
{
  "ok": true,
  "result": {
    "model_type": "logistic_regression",
    "total_predictions": 50,
    "correct_predictions": 27,
    "accuracy": 54.00,
    "precision": 56.52,
    "recall": 61.90,
    "up_predictions": 23,
    "down_predictions": 27,
    "risk_warning": "Backtested results may be subject to..."
  }
}
```

### GET /api/ml/models

List available model types.

**Response**:
```json
{
  "ok": true,
  "models": [
    {
      "name": "MA Crossover Predictor",
      "type": "ma_crossover",
      "description": "Predicts based on moving average...",
      "complexity": "low"
    },
    {
      "name": "Logistic Regression",
      "type": "logistic_regression",
      "description": "Binary classification using...",
      "complexity": "low"
    },
    {
      "name": "Random Forest Classifier",
      "type": "random_forest",
      "description": "Ensemble of decision trees...",
      "complexity": "high"
    }
  ]
}
```

## Usage Examples

### Python API

```python
from scripts.data_fetcher import get_stock_history
from scripts.ml_predictor import (
    train_model,
    predict_next_day,
    backtest_prediction,
    get_available_models,
)

# 1. Get historical data
history = get_stock_history("000001", days=120)

# 2. List available models
models = get_available_models()
print(models)

# 3. Train a model
result = train_model("000001", history, model_type="logistic_regression")
print(f"Test Accuracy: {result['test_accuracy']}%")

# 4. Get next-day prediction
prediction = predict_next_day("000001", history, model_type="logistic_regression")
print(f"Direction: {prediction['direction']}")
print(f"Probability: {prediction['probability']:.2%}")
print(f"Confidence: {prediction['confidence']}")

# 5. Backtest
report = backtest_prediction(history, model_type="logistic_regression", days=60)
print(f"Backtest Accuracy: {report['accuracy']}%")
```

### CLI

```bash
# List available models
python -m scripts.ml_predictor list

# Get prediction for a stock
python -m scripts.ml_predictor predict --code 000001 --model logistic_regression

# Backtest a model
python -m scripts.ml_predictor backtest --code 000001 --model random_forest --days 60
```

### Flask API

```bash
# Train model
curl -X POST http://localhost:5001/api/ml/train \
  -H "Content-Type: application/json" \
  -d '{"code": "000001", "model_type": "logistic_regression"}'

# Get prediction
curl -X POST http://localhost:5001/api/ml/predict \
  -H "Content-Type: application/json" \
  -d '{"code": "000001", "model_type": "logistic_regression"}'

# Backtest
curl "http://localhost:5001/api/ml/backtest?code=000001&model_type=logistic_regression&days=60"

# List models
curl "http://localhost:5001/api/ml/models"
```

## Limitations & Caveats

### 1. Market Efficiency

In efficient markets, all available information is already reflected in stock prices. This means:
- Historical patterns may not persist
- Technical indicators have diminishing returns
- Random walk hypothesis suggests prediction is fundamentally limited

### 2. Overfitting Risk

ML models can easily overfit to historical noise:
- **Random Forest**: Prone to fitting on idiosyncratic patterns
- **Logistic Regression**: More resistant but still vulnerable
- **Solution**: We use train/test splits and limit model complexity

### 3. Non-Stationarity

Financial time series are non-stationary:
- Distributions change over time
- What worked in the past may not work in the future
- **Our approach**: Time-based train/test splits, not random splits

### 4. Transaction Costs

Real trading involves costs:
- Brokerage commissions
- Slippage
- Spread
- These can erode any theoretical edge

### 5. Survival Bias

Backtests only evaluate stocks that survived:
- We cannot predict delistings
- Survivors may have different characteristics than the average

### 6. Correlation ≠ Causation

Even if patterns predict direction:
- The underlying mechanism may be coincidental
- Exploiting the pattern may cause it to disappear (alpha decay)

## Performance Expectations

Based on research and backtesting:

| Model | Expected Accuracy | Use Case |
|-------|-------------------|----------|
| MA Crossover | 50-53% | Trend confirmation |
| Logistic Regression | 52-56% | Baseline predictions |
| Random Forest | 50-58% | Pattern detection |

**Note**: 50% accuracy is random guessing. Even 55% is considered good in the literature.

## Recommended Workflow

1. **Start with MA Crossover** - Quick baseline, interpretable
2. **Try Logistic Regression** - Better probability estimates
3. **Experiment with Random Forest** - For feature importance analysis
4. **Always backtest** - Use `backtest_prediction()` with at least 60 days
5. **Validate on fresh data** - Never overfit to in-sample performance
6. **Use predictions as one input** - Combine with fundamental analysis and other signals

## Files

- `scripts/ml_predictor.py` - Core ML prediction module
- `tests/test_ml_predictor.py` - Test suite
- `docs/ml-prediction.md` - This documentation

## Dependencies

```
scikit-learn>=1.3.0
pandas>=2.0.0
numpy>=1.24.0
```

Install with:
```bash
pip install scikit-learn pandas numpy
```
