"""
core/bot_controller.py
BotController — bridge between the FastAPI API and the execution engine.
Manages the bot lifecycle as an asyncio background task.
Instantiated once in api/server.py lifespan.
"""
import asyncio
from datetime import datetime, timezone
from typing import Optional

from config.logging_config import get_logger
from config.settings import settings
from core.state import state

logger = get_logger(__name__)


class BotController:
    """
    Singleton-safe bot lifecycle manager.
    start() / stop() / set_mode() are the only entry points from the API.
    """

    def __init__(self) -> None:
        self._task: Optional[asyncio.Task] = None
        self._daily_reset_task: Optional[asyncio.Task] = None

        # Launch daily reset background loop
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                self._daily_reset_task = loop.create_task(self._daily_reset_loop())
        except RuntimeError:
            pass  # No event loop at init time — task started later

    # ------------------------------------------------------------------
    # Start
    # ------------------------------------------------------------------

    async def start(self, symbol: str = "BTCUSDT", interval: str = "1h") -> dict:
        """
        Instantiate broker, strategy, risk manager, and launch bot loop as background task.
        Sets state.bot_status = RUNNING.
        """
        # Guard: already running
        if state.bot_status == "RUNNING":
            return {"success": False, "message": "Bot is already running."}

        # Guard: LIVE without confirmation
        if settings.trading_mode == "LIVE" and not settings.confirm_live_trading:
            return {
                "success": False,
                "message": "LIVE trading requires CONFIRM_LIVE_TRADING=true in .env. Safety gate active.",
            }

        try:
            from ai.model import AIModel
            from execution.live_trader import LiveTrader
            from risk.manager import RiskManager
            from strategy.hybrid_strategy import HybridStrategy

            # Select broker based on trading mode
            if settings.trading_mode == "PAPER":
                from execution.paper_trader import PaperTrader
                broker = PaperTrader()
            else:
                from broker.binance_futures import BinanceFuturesBroker
                broker = BinanceFuturesBroker()

            if not broker.connect():
                return {"success": False, "message": "Failed to connect to broker."}

            # Initialize components
            risk_manager = RiskManager()
            balance = broker.get_balance()
            risk_manager.set_day_start_balance(balance)

            ai_model = AIModel(settings.model_path)
            ai_model.load()

            strategy = HybridStrategy()

            trader = LiveTrader(
                broker=broker,
                strategy=strategy,
                risk_manager=risk_manager,
                ai_model=ai_model,
                symbol=symbol,
                interval=interval,
            )

            # Update state
            state.update_many("bot", {
                "bot_status": "RUNNING",
                "trading_mode": settings.trading_mode,
                "started_at": datetime.now(timezone.utc),
            })
            state.update("market", "current_symbol", symbol)

            # Launch as background task
            loop = asyncio.get_event_loop()
            self._task = loop.create_task(trader.run())

            # Start daily reset loop if not running
            if self._daily_reset_task is None or self._daily_reset_task.done():
                self._daily_reset_task = loop.create_task(self._daily_reset_loop())

            logger.info(
                "Bot started: symbol=%s interval=%s mode=%s",
                symbol, interval, settings.trading_mode,
            )
            return {
                "success": True,
                "message": f"Bot started — {symbol} {interval} [{settings.trading_mode}]",
                "symbol": symbol,
                "interval": interval,
                "mode": settings.trading_mode,
            }

        except Exception as exc:
            logger.error("BotController.start() failed: %s", exc, exc_info=True)
            state.update("bot", "bot_status", "ERROR")
            return {"success": False, "message": str(exc)}

    # ------------------------------------------------------------------
    # Stop
    # ------------------------------------------------------------------

    async def stop(self) -> dict:
        """
        Graceful shutdown — sets bot_status=STOPPED, waits for task to finish (10s timeout).
        """
        if state.bot_status not in ("RUNNING", "PAUSED", "ERROR"):
            return {"success": False, "message": "Bot is not currently running."}

        state.update("bot", "bot_status", "STOPPED")
        logger.info("Bot stop requested. Waiting for loop to exit…")

        if self._task and not self._task.done():
            try:
                await asyncio.wait_for(self._task, timeout=10.0)
            except asyncio.TimeoutError:
                logger.warning("Bot loop did not exit within 10s — cancelling task.")
                self._task.cancel()
            except Exception as exc:
                logger.error("Error waiting for bot task: %s", exc)

        self._task = None
        logger.info("Bot stopped.")
        return {"success": True, "message": "Bot stopped."}

    # ------------------------------------------------------------------
    # Mode switch
    # ------------------------------------------------------------------

    def set_mode(self, mode: str) -> dict:
        """Change trading mode — only allowed when bot is STOPPED."""
        if state.bot_status == "RUNNING":
            return {"success": False, "message": "Cannot change mode while bot is running. Stop the bot first."}

        state.update("bot", "trading_mode", mode)
        logger.info("Trading mode changed to: %s", mode)
        return {"success": True, "message": f"Mode set to {mode}", "mode": mode}

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def get_status(self) -> dict:
        """Return current bot status snapshot."""
        return {
            "bot_status": state.bot_status,
            "trading_mode": state.trading_mode,
            "started_at": state._to_str(state.started_at),
            "last_heartbeat": state._to_str(state.last_heartbeat),
        }

    # ------------------------------------------------------------------
    # Daily reset loop
    # ------------------------------------------------------------------

    async def _daily_reset_loop(self) -> None:
        """
        Background task that fires at UTC midnight every day:
        1. Logs daily summary
        2. Calls state.reset_daily()
        3. Resets risk manager day-start balance
        """
        import math
        import time

        while True:
            try:
                now_ts = time.time()
                # Seconds until next UTC midnight
                seconds_per_day = 86400
                next_midnight = math.ceil(now_ts / seconds_per_day) * seconds_per_day
                sleep_secs = next_midnight - now_ts
                await asyncio.sleep(max(sleep_secs, 1))

                # Log daily summary before reset
                try:
                    from monitoring.report import ReportGenerator
                    reporter = ReportGenerator()
                    reporter.log_daily_summary()
                except Exception as exc:
                    logger.error("Daily summary log failed: %s", exc)

                # Reset daily counters
                state.reset_daily()
                logger.info("Daily risk counters reset at UTC midnight.")

            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Daily reset loop error: %s", exc)
                await asyncio.sleep(60)
