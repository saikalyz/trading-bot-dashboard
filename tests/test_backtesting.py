"""
tests/test_backtesting.py
Tests for backtesting/engine.py run_backtest().
"""
import pickle
import os

import numpy as np
import pandas as pd
import pytest

from tests.mocks.mock_broker import _make_ohlcv


def _create_fake_model(path: str):
    """Create a fake model pickle that returns 0.5 for all predictions."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from features.engine import FeatureEngine

    feature_cols = FeatureEngine.feature_columns()
    n_features = len(feature_cols)

    # Fit on dummy data
    X = np.random.default_rng(42).normal(size=(200, n_features))
    y = np.array([0, 1] * 100)
    scaler = StandardScaler().fit(X)
    model = LogisticRegression(max_iter=100).fit(scaler.transform(X), y)

    bundle = {"model": model, "scaler": scaler, "feature_columns": feature_cols, "model_name": "LogisticRegression"}
    with open(path, "wb") as f:
        pickle.dump(bundle, f)


def test_backtest_returns_metrics(tmp_path, monkeypatch):
    """run_backtest returns all required metric keys."""
    from data.storage import DataStorage
    from features.engine import FeatureEngine

    db_path = str(tmp_path / "bt.db")
    model_path = str(tmp_path / "model.pkl")

    # Seed DB with data
    storage = DataStorage(db_path)
    df = _make_ohlcv(300)
    storage.save_candles(df, "BTCUSDT", "1h")

    # Create fake model
    _create_fake_model(model_path)

    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("MODEL_PATH", model_path)

    # Reload settings with patched env
    import importlib
    import config.settings as cs
    importlib.reload(cs)

    from backtesting.engine import run_backtest
    results = run_backtest(symbol="BTCUSDT", interval="1h", initial_balance=1000.0)

    required_keys = [
        "total_trades", "winning_trades", "losing_trades", "win_rate",
        "total_pnl", "total_pnl_pct", "max_drawdown", "sharpe_ratio",
        "avg_trade_pnl", "best_trade", "worst_trade",
    ]
    for key in required_keys:
        assert key in results, f"Missing key: {key}"


def test_win_rate_between_0_and_1(tmp_path, monkeypatch):
    """win_rate must be between 0 and 1."""
    from data.storage import DataStorage
    db_path = str(tmp_path / "bt2.db")
    model_path = str(tmp_path / "model2.pkl")
    storage = DataStorage(db_path)
    df = _make_ohlcv(300)
    storage.save_candles(df, "BTCUSDT", "1h")
    _create_fake_model(model_path)

    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("MODEL_PATH", model_path)

    import importlib
    import config.settings as cs
    importlib.reload(cs)

    from backtesting.engine import run_backtest
    results = run_backtest(symbol="BTCUSDT", interval="1h")

    if results.get("total_trades", 0) > 0:
        assert 0.0 <= results["win_rate"] <= 1.0
