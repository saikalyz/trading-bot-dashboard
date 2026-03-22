"""
broker/interface.py
Abstract base class for all broker implementations.
All broker calls in the entire codebase go through this interface.
"""
from abc import ABC, abstractmethod

import pandas as pd


class BrokerInterface(ABC):
    """
    Abstract broker interface.
    Implementations: BinanceFuturesBroker, PaperTrader.
    """

    @abstractmethod
    def connect(self) -> bool:
        """Establish connection to broker. Returns True on success."""
        ...

    @abstractmethod
    def reconnect(self) -> bool:
        """Reconnect after a dropped connection."""
        ...

    @abstractmethod
    def get_balance(self) -> float:
        """Return available USDT balance."""
        ...

    @abstractmethod
    def get_candles(self, symbol: str, interval: str, limit: int = 100) -> pd.DataFrame:
        """
        Return OHLCV DataFrame with columns:
        [timestamp, open, high, low, close, volume]
        Ordered by timestamp ascending.
        """
        ...

    @abstractmethod
    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
    ) -> dict:
        """
        Place an order.
        Returns dict with at least: {order_id, status, price}
        """
        ...

    @abstractmethod
    def close_position(self, symbol: str) -> dict:
        """
        Close the current open position for the symbol.
        Returns dict with at least: {order_id, status, pnl}
        """
        ...

    @abstractmethod
    def get_open_positions(self) -> list[dict]:
        """Return a list of currently open positions."""
        ...

    @abstractmethod
    def get_order_status(self, order_id: str, symbol: str) -> dict:
        """Return the current status of a specific order."""
        ...

    @abstractmethod
    def set_leverage(self, symbol: str, leverage: int) -> None:
        """
        Set leverage for a symbol.
        Raises ValueError if leverage > 5.
        """
        ...
