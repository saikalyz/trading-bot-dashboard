"""
execution/live_trader.py
LiveTrader — the core async bot loop.
Waits for candle close, fetches data, computes features, generates signal,
validates risk, executes trade. Works identically for TESTNET, LIVE, and PAPER —
broker injected via interface.
"""
import asyncio
import math
from datetime import datetime, timezone

from ai.model import AIModel
from broker.interface import BrokerInterface
from config.logging_config import get_logger
from config.settings import settings
from core.state import state
from features.engine import FeatureEngine
from risk.manager import RiskManager
from strategy.base import StrategyInterface

logger = get_logger(__name__)

_CANDLE_FETCH_LIMIT = 100
_MAX_CYCLE_ERRORS = 3


class LiveTrader:
    """
    Async bot loop.
    Injected with broker, strategy, risk_manager, and ai_model at construction time.
    Runs until state.bot_status == 'STOPPED'.
    """

    def __init__(
        self,
        broker: BrokerInterface,
        strategy: StrategyInterface,
        risk_manager: RiskManager,
        ai_model: AIModel,
        symbol: str = "BTCUSDT",
        interval: str = "1h",
    ) -> None:
        self._broker = broker
        self._strategy = strategy
        self._risk_manager = risk_manager
        self._ai_model = ai_model
        self._symbol = symbol
        self._interval = interval
        self._feature_engine = FeatureEngine()
        self._consecutive_cycle_errors = 0

    # ------------------------------------------------------------------
    # Main async loop
    # ------------------------------------------------------------------

    async def run(self) -> None:
        """
        Async loop that runs until state.bot_status == 'STOPPED'.
        Each cycle:
        1. Heartbeat
        2. Cooldown check
        3. Risk gate
        4. Fetch candles
        5. Feature engineering
        6. AI prediction
        7. Signal generation
        8. Trade execution (if signal + allowed + no open position)
        9. Position exit check
        10. Balance refresh
        11. Sleep to next candle close
        """
        logger.info(
            "LiveTrader started: %s %s mode=%s",
            self._symbol, self._interval, settings.trading_mode,
        )

        while state.get("bot", "bot_status") in ("RUNNING", "PAUSED"):
            if state.get("bot", "bot_status") == "PAUSED":
                await asyncio.sleep(5)
                continue

            try:
                await self._run_cycle()
                self._consecutive_cycle_errors = 0

            except Exception as exc:
                self._consecutive_cycle_errors += 1
                logger.error(
                    "Cycle error #%d: %s",
                    self._consecutive_cycle_errors,
                    exc,
                    exc_info=True,
                )
                state.update_many("errors", {
                    "last_error": str(exc),
                    "last_error_time": datetime.now(timezone.utc),
                    "error_count_session": (state.error_count_session or 0) + 1,
                })

                if self._consecutive_cycle_errors >= _MAX_CYCLE_ERRORS:
                    logger.critical(
                        "%d consecutive cycle errors — setting bot status to ERROR.",
                        _MAX_CYCLE_ERRORS,
                    )
                    state.update("bot", "bot_status", "ERROR")
                    break

                await asyncio.sleep(10)
                continue

            # Sleep until next candle close
            sleep_secs = self.calculate_sleep_seconds(self._interval)
            logger.debug("Sleeping %.1fs until next candle close…", sleep_secs)
            await asyncio.sleep(sleep_secs)

        logger.info("LiveTrader loop exited. Final status: %s", state.bot_status)

    # ------------------------------------------------------------------
    # Single cycle
    # ------------------------------------------------------------------

    async def _run_cycle(self) -> None:
        """Execute one complete trading cycle."""

        # 1. Heartbeat
        state.update("bot", "last_heartbeat", datetime.now(timezone.utc))

        # 2. Cooldown check
        self._risk_manager.check_cooldown_expiry()

        # 3. Check risk gate
        allowed, reason = self._risk_manager.is_trade_allowed()

        # 4. Fetch candles
        df_raw = self._broker.get_candles(
            self._symbol, self._interval, limit=_CANDLE_FETCH_LIMIT
        )
        if df_raw.empty:
            logger.warning("Empty candle data returned. Skipping cycle.")
            return

        # 5. Feature engineering
        df = self._feature_engine.compute(df_raw)
        if df.empty:
            logger.warning("Feature engine returned empty DataFrame. Skipping cycle.")
            return

        # Update current price in state
        current_price = float(df["close"].iloc[-1])
        state.update("market", "current_price", current_price)
        state.update("market", "last_candle_close", datetime.now(timezone.utc))
        state.update("market", "current_symbol", self._symbol)

        # 6. AI probability
        ai_proba = self._ai_model.predict_proba(df)

        # 7. Generate signal
        signal = self._strategy.generate_signal(df, ai_proba)

        # 8. Write signal to state
        state.update_many("signals", {
            "last_signal": signal,
            "last_ai_probability": ai_proba,
            "last_signal_time": datetime.now(timezone.utc),
        })

        logger.info(
            "Cycle: price=%.4f signal=%s ai_p=%.4f allowed=%s",
            current_price, signal, ai_proba, allowed,
        )

        # 9. Open trade if conditions met
        has_open_position = state.get("active_trade", "trade_id") is not None

        if signal != "NONE" and allowed and not has_open_position:
            balance = self._broker.get_balance()
            qty = self._risk_manager.calculate_position_size(balance, current_price)

            if qty <= 0:
                logger.warning("Position size too small. Skipping trade.")
                return

            side = "BUY" if signal == "BUY" else "SELL"
            try:
                order = self._broker.place_order(self._symbol, side, qty)
                logger.info(
                    "Order placed: side=%s qty=%.4f order_id=%s",
                    side, qty, order.get("order_id"),
                )
            except Exception as exc:
                logger.error("Order placement failed: %s", exc)
                return

        # 10. Check exit condition — close after 1 candle (basic strategy)
        elif has_open_position:
            await self._check_exit()

        # 11. Refresh balance
        try:
            self._broker.get_balance()
        except Exception as exc:
            logger.warning("Balance fetch failed: %s", exc)

    # ------------------------------------------------------------------
    # Exit logic
    # ------------------------------------------------------------------

    async def _check_exit(self) -> None:
        """
        Close the open position.
        Basic implementation: close after holding 1 candle.
        More sophisticated exit logic (SL/TP) can be added here.
        """
        current_price = state.get("market", "current_price") or 0.0
        entry_price = state.get("active_trade", "entry_price") or 0.0
        direction = state.get("active_trade", "direction")
        quantity = state.get("active_trade", "quantity") or 0.0

        if entry_price == 0:
            return

        # Calculate unrealised PnL for display
        if direction == "LONG":
            unrealised = (current_price - entry_price) * quantity
        else:
            unrealised = (entry_price - current_price) * quantity

        state.update("active_trade", "unrealised_pnl", round(unrealised, 4))

        # Close the position
        result = self._broker.close_position(self._symbol)
        pnl = result.get("pnl", 0.0)

        logger.info(
            "Position closed: direction=%s pnl=%.4f",
            direction, pnl,
        )

        # Record outcome with risk manager
        self._risk_manager.record_trade_outcome(pnl)

    # ------------------------------------------------------------------
    # Candle timing
    # ------------------------------------------------------------------

    @staticmethod
    def calculate_sleep_seconds(interval: str) -> float:
        """
        Calculate seconds until the next candle close for the given interval.
        Sleeps precisely to avoid busy-polling.
        """
        import time

        interval_seconds = {
            "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
            "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600,
            "8h": 28800, "12h": 43200, "1d": 86400,
        }.get(interval, 3600)

        now_ts = time.time()
        # Next candle close = next multiple of interval_seconds from epoch
        next_close_ts = math.ceil(now_ts / interval_seconds) * interval_seconds
        sleep = next_close_ts - now_ts

        # Add 2s buffer to ensure the candle is actually closed
        return max(sleep + 2.0, 5.0)
