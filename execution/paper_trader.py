"""
execution/paper_trader.py
PaperTrader — simulates live trading in real-time without sending real orders to Binance.
Mirrors the live broker interface exactly; broker is swapped by trading_mode, not if/else blocks.
"""
import uuid
from datetime import datetime, timezone

import pandas as pd

from broker.binance_futures import BinanceFuturesBroker
from broker.interface import BrokerInterface
from config.logging_config import get_logger
from config.settings import settings
from core.state import state

logger = get_logger(__name__)


class PaperTrader(BrokerInterface):
    """
    Paper trading implementation of BrokerInterface.
    Simulates fills using current market price from SharedState.
    Real candle data still comes from Binance (via _real_broker).
    """

    def __init__(self) -> None:
        self._real_broker = BinanceFuturesBroker()
        self._simulated_balance = settings.paper_balance
        self._open_position: dict | None = None

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    def connect(self) -> bool:
        """Connect the underlying real broker for market data."""
        connected = self._real_broker.connect()
        if connected:
            # Seed the paper balance into state
            state.update("account", "balance", self._simulated_balance)
            logger.info(
                "PaperTrader connected. Simulated balance: %.2f USDT",
                self._simulated_balance,
            )
        return connected

    def reconnect(self) -> bool:
        return self._real_broker.reconnect()

    # ------------------------------------------------------------------
    # Account (simulated)
    # ------------------------------------------------------------------

    def get_balance(self) -> float:
        """Return simulated balance from SharedState."""
        bal = state.get("account", "balance")
        return float(bal) if bal is not None else self._simulated_balance

    # ------------------------------------------------------------------
    # Market data (real — paper trading uses real prices)
    # ------------------------------------------------------------------

    def get_candles(
        self,
        symbol: str,
        interval: str,
        limit: int = 100,
    ) -> pd.DataFrame:
        """Delegates to real broker — paper trading uses live market data."""
        return self._real_broker.get_candles(symbol, interval, limit=limit)

    # ------------------------------------------------------------------
    # Orders (simulated)
    # ------------------------------------------------------------------

    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: float,
        order_type: str = "MARKET",
    ) -> dict:
        """
        Simulate order fill using current market price from SharedState.
        Records trade as OPEN in SharedState.
        """
        current_price = state.get("market", "current_price")
        if current_price is None:
            # Fallback: fetch latest close price
            df = self._real_broker.get_candles(symbol, "1m", limit=1)
            current_price = float(df["close"].iloc[-1]) if not df.empty else 0.0

        direction = "LONG" if side.upper() == "BUY" else "SHORT"
        trade_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)

        trade = {
            "trade_id": trade_id,
            "symbol": symbol,
            "direction": direction,
            "entry_price": current_price,
            "exit_price": None,
            "quantity": quantity,
            "pnl": None,
            "status": "OPEN",
            "opened_at": now,
            "closed_at": None,
            "mode": "PAPER",
        }

        state.add_trade(trade)
        state.update_many("active_trade", {
            "trade_id": trade_id,
            "direction": direction,
            "entry_price": current_price,
            "quantity": quantity,
            "opened_at": now,
            "unrealised_pnl": 0.0,
        })

        self._open_position = {
            "trade_id": trade_id,
            "symbol": symbol,
            "direction": direction,
            "entry_price": current_price,
            "quantity": quantity,
        }

        logger.info(
            "PAPER order placed: %s %s %.4f @ %.4f",
            direction, symbol, quantity, current_price,
        )

        return {
            "order_id": trade_id,
            "status": "FILLED",
            "price": current_price,
        }

    def close_position(self, symbol: str) -> dict:
        """
        Close simulated position using current market price.
        Calculates P&L, updates state, calls RiskManager.
        """
        if self._open_position is None:
            return {"order_id": None, "status": "NO_POSITION", "pnl": 0.0}

        current_price = state.get("market", "current_price")
        if current_price is None:
            df = self._real_broker.get_candles(symbol, "1m", limit=1)
            current_price = float(df["close"].iloc[-1]) if not df.empty else 0.0

        pos = self._open_position
        entry = pos["entry_price"]
        qty = pos["quantity"]
        direction = pos["direction"]
        trade_id = pos["trade_id"]

        if direction == "LONG":
            pnl = (current_price - entry) * qty
        else:
            pnl = (entry - current_price) * qty

        pnl = round(pnl, 6)
        now = datetime.now(timezone.utc)

        # Update simulated balance
        self._simulated_balance += pnl
        state.update("account", "balance", round(self._simulated_balance, 4))

        # Update trade in state
        state.update_trade(trade_id, {
            "exit_price": current_price,
            "pnl": pnl,
            "status": "CLOSED",
            "closed_at": now.isoformat(),
        })

        # Clear active trade
        state.update_many("active_trade", {
            "trade_id": None,
            "direction": None,
            "entry_price": None,
            "quantity": None,
            "opened_at": None,
            "unrealised_pnl": None,
        })

        # Update performance
        total = state.get("performance", "total_trades") + 1
        wins = state.get("performance", "winning_trades") + (1 if pnl > 0 else 0)
        losses = state.get("performance", "losing_trades") + (1 if pnl <= 0 else 0)
        total_pnl = (state.get("performance", "total_pnl") or 0.0) + pnl
        balance = self._simulated_balance
        peak = max(state.get("performance", "peak_balance") or balance, balance)
        drawdown = max(state.get("performance", "max_drawdown") or 0.0,
                       (peak - balance) / peak if peak > 0 else 0.0)

        state.update_many("performance", {
            "total_trades": total,
            "winning_trades": wins,
            "losing_trades": losses,
            "total_pnl": round(total_pnl, 4),
            "peak_balance": round(peak, 4),
            "max_drawdown": round(drawdown, 4),
        })

        self._open_position = None

        logger.info(
            "PAPER position closed: %s %s pnl=%.4f new_balance=%.4f",
            direction, symbol, pnl, self._simulated_balance,
        )

        return {"order_id": trade_id, "status": "CLOSED", "pnl": pnl}

    # ------------------------------------------------------------------
    # Other interface methods
    # ------------------------------------------------------------------

    def get_open_positions(self) -> list[dict]:
        """Return simulated open position."""
        if self._open_position is None:
            return []
        return [self._open_position]

    def get_order_status(self, order_id: str, symbol: str) -> dict:
        if self._open_position and self._open_position.get("trade_id") == order_id:
            return {"order_id": order_id, "status": "FILLED", "price": self._open_position["entry_price"]}
        return {"order_id": order_id, "status": "CLOSED", "price": 0.0}

    def set_leverage(self, symbol: str, leverage: int) -> None:
        """No-op for paper trading (no actual leverage set)."""
        if leverage > 5:
            raise ValueError(f"Leverage {leverage}x exceeds safety cap of 5x.")
        logger.debug("PAPER set_leverage: %s %dx (simulated)", symbol, leverage)

    def start_candle_stream(self, symbol: str, interval: str, callback) -> None:
        """Delegate to real broker for live price stream."""
        self._real_broker.start_candle_stream(symbol, interval, callback)

    def stop_candle_stream(self) -> None:
        """Delegate stop to real broker."""
        self._real_broker.stop_candle_stream()
