"""
tests/conftest.py
Shared pytest fixtures.
"""
import os
import tempfile

import numpy as np
import pandas as pd
import pytest

from tests.mocks.mock_broker import MockBroker, _make_ohlcv


@pytest.fixture
def mock_broker():
    """Yields a connected MockBroker instance."""
    broker = MockBroker()
    broker.connect()
    yield broker


@pytest.fixture
def test_db(tmp_path):
    """Yields a temporary SQLite DB path, cleaned up after test."""
    db_path = str(tmp_path / "test_trading.db")
    yield db_path


@pytest.fixture
def sample_ohlcv_df():
    """Yields a 200-row OHLCV DataFrame."""
    return _make_ohlcv(200)


@pytest.fixture
def enriched_df(sample_ohlcv_df):
    """Yields sample_ohlcv_df passed through FeatureEngine."""
    from features.engine import FeatureEngine
    engine = FeatureEngine()
    return engine.compute(sample_ohlcv_df)


@pytest.fixture(autouse=True)
def patch_env(monkeypatch):
    """
    Set required env vars so Settings() doesn't raise during tests.
    Uses PAPER mode — no real API keys required.
    """
    monkeypatch.setenv("TRADING_MODE", "PAPER")
    monkeypatch.setenv("BINANCE_API_KEY", "test_key_1234")
    monkeypatch.setenv("BINANCE_API_SECRET", "test_secret_5678")
    monkeypatch.setenv("CONFIRM_LIVE_TRADING", "false")
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    monkeypatch.setenv("DB_PATH", ":memory:")
    monkeypatch.setenv("MODEL_PATH", "/tmp/test_model.pkl")
    monkeypatch.setenv("PAPER_BALANCE", "1000.0")
