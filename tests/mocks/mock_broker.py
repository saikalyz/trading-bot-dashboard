"""
tests/mocks/mock_broker.py
Mock broker that implements BrokerInterface with deterministic responses.
No real network calls. Used by all tests.
"""
import numpy as np
import pandas as pd

from broker.interface import BrokerInterface


def _make_ohlcv(n: int = 200, start_price: float = 50000.0) -> pd.DataFrame:
    """Generate a deterministic OHLCV DataFrame with n rows."""
    rng = np.random.default_rng(42)
    timestamps = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    closes = start_price + np.cumsum(rng.normal(0, 100, n))
    highs = closes + rng.uniform(50, 200, n)
    lows = closes - rng.uniform(50, 200, n)
    opens = closes + rng.normal(0, 50, n)
    volumes = rng.uniform(100, 1000, n)

    return pd.DataFrame({
        "timestamp": timestamps,
        "open": opens.astype("float64"),
        "high": highs.astype("float64"),
        "low": lows.astype("float64"),
        "close": closes.astype("float64"),
        "volume": volumes.astype("float64"),
    })


class MockBroker(BrokerInterface):
    """Mock broker with hardcoded deterministic responses."""

    def __init__(self) -> None:
        self._connected = False
        self._leverage: dict = {}

    def connect(self) -> bool:
        self._connected = True
        return True

    def reconnect(self) -> bool:
        self._connected = True
        return True

    def get_balance(self) -> float:
        return 1000.0

    def get_candles(self, symbol: str, interval: str, limit: int = 100) -> pd.DataFrame:
        df = _make_ohlcv(limit)
        return df

    def place_order(self, symbol: str, side: str, quantity: float, order_type: str = "MARKET") -> dict:
        return {
            "order_id": "test-123",
            "status": "FILLED",
            "price": 50000.0,
        }

    def close_position(self, symbol: str) -> dict:
        return {
            "order_id": "test-456",
            "status": "FILLED",
            "pnl": 5.0,
        }

    def get_open_positions(self) -> list[dict]:
        return []

    def get_order_status(self, order_id: str, symbol: str) -> dict:
        return {"order_id": order_id, "status": "FILLED", "price": 50000.0}

    def set_leverage(self, symbol: str, leverage: int) -> None:
        if leverage > 5:
            raise ValueError(f"Leverage {leverage}x exceeds cap of 5x")
        self._leverage[symbol] = leverage
