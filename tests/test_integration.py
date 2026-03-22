"""
tests/test_integration.py
End-to-end integration tests using MockBroker.
No real Binance API calls. No .env required.
"""
import pytest

from features.engine import FeatureEngine
from strategy.hybrid_strategy import HybridStrategy
from tests.mocks.mock_broker import MockBroker, _make_ohlcv


def test_full_feature_to_signal_cycle():
    """
    collect features → generate signal → check that signal is one of BUY/SELL/NONE
    """
    broker = MockBroker()
    broker.connect()

    df_raw = broker.get_candles("BTCUSDT", "1h", limit=150)
    engine = FeatureEngine()
    df = engine.compute(df_raw)

    assert not df.empty, "FeatureEngine returned empty DataFrame"

    strategy = HybridStrategy()
    signal = strategy.generate_signal(df, ai_probability=0.5)

    assert signal in ("BUY", "SELL", "NONE")


def test_mock_broker_order_cycle():
    """place_order → close_position returns expected structure."""
    broker = MockBroker()
    broker.connect()

    order = broker.place_order("BTCUSDT", "BUY", 0.001)
    assert order["status"] == "FILLED"
    assert "order_id" in order
    assert order["price"] > 0

    close = broker.close_position("BTCUSDT")
    assert "pnl" in close


def test_risk_position_size_integration():
    """Full risk → position size → trade cycle without crashing."""
    from risk.manager import RiskManager
    rm = RiskManager()
    rm.set_day_start_balance(1000.0)

    allowed, reason = rm.is_trade_allowed()
    assert allowed is True

    size = rm.calculate_position_size(balance=1000.0, entry_price=50000.0)
    assert size > 0

    # Simulate a win
    rm.record_trade_outcome(pnl=10.0)
    # Simulate a loss
    rm.record_trade_outcome(pnl=-5.0)


def test_feature_engine_stateless():
    """FeatureEngine can be called twice on different DataFrames without side effects."""
    engine = FeatureEngine()

    df1 = _make_ohlcv(200, start_price=50000.0)
    df2 = _make_ohlcv(200, start_price=30000.0)

    result1 = engine.compute(df1)
    result2 = engine.compute(df2)

    # Verify they're different
    assert result1["close"].mean() != result2["close"].mean()
    # Both should have feature columns
    for col in FeatureEngine.feature_columns():
        assert col in result1.columns
        assert col in result2.columns
