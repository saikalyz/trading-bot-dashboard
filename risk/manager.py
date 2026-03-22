"""
risk/manager.py
RiskManager — strict risk controls for the bot.
Reads/writes to SharedState. Never imports from broker, strategy, or execution.
"""
from datetime import datetime, timezone, timedelta
from typing import Tuple

from config.logging_config import get_logger
from core.state import state

logger = get_logger(__name__)

# Risk parameters
_MAX_RISK_PER_TRADE = 0.01      # 1% of balance
_MAX_CONSECUTIVE_LOSSES = 3     # cooldown after 3 consecutive losses
_DAILY_LOSS_CAP = 0.05          # 5% of day-start balance
_COOLDOWN_MINUTES = 60          # cooldown duration after max consecutive losses
_LOT_PRECISION = 3              # decimal places for position size rounding


class RiskManager:
    """
    Validates whether a trade is allowed and updates risk state after each outcome.
    Singleton-safe — reads/writes via state singleton.
    """

    def __init__(self) -> None:
        # Track day-start balance for daily cap calculation
        self._day_start_balance: float | None = None

    # ------------------------------------------------------------------
    # Trade gate
    # ------------------------------------------------------------------

    def is_trade_allowed(self) -> Tuple[bool, str]:
        """
        Returns (True, '') if trading is allowed.
        Returns (False, reason) if blocked.

        Checks in order:
        1. Global trading_allowed flag
        2. Active cooldown
        3. Daily loss cap hit
        """
        # Check active cooldown
        cooldown_until = state.get("risk", "cooldown_until")
        if cooldown_until is not None:
            if isinstance(cooldown_until, str):
                cooldown_until = datetime.fromisoformat(cooldown_until)
            if datetime.now(timezone.utc) < cooldown_until:
                remaining = (cooldown_until - datetime.now(timezone.utc)).seconds // 60
                return False, f"In cooldown — {remaining}m remaining"

        if state.get("risk", "daily_loss_cap_hit"):
            return False, "Daily loss cap reached — trading suspended until midnight"

        if not state.get("risk", "trading_allowed"):
            return False, "Trading not allowed (check risk state)"

        return True, ""

    # ------------------------------------------------------------------
    # Position sizing
    # ------------------------------------------------------------------

    def calculate_position_size(
        self,
        balance: float,
        entry_price: float,
    ) -> float:
        """
        Returns quantity to trade: (balance * max_risk_per_trade) / entry_price.
        Rounds down to LOT_PRECISION decimal places.
        Minimum quantity is 0.001.
        """
        if balance <= 0 or entry_price <= 0:
            return 0.0
        raw_qty = (balance * _MAX_RISK_PER_TRADE) / entry_price
        qty = round(raw_qty, _LOT_PRECISION)
        return max(qty, 0.001)

    # ------------------------------------------------------------------
    # Post-trade risk update
    # ------------------------------------------------------------------

    def record_trade_outcome(self, pnl: float) -> None:
        """
        Called after every trade close.
        Updates consecutive_losses, daily_loss, cooldown, trading_allowed.
        Writes all changes to SharedState.
        """
        balance = state.get("account", "balance") or 0.0
        if self._day_start_balance is None:
            self._day_start_balance = balance

        consecutive = state.get("risk", "consecutive_losses") or 0
        daily_loss = state.get("risk", "daily_loss") or 0.0

        if pnl < 0:
            consecutive += 1
            daily_loss += abs(pnl)
            logger.info("Loss recorded: pnl=%.4f | consecutive_losses=%d | daily_loss=%.4f", pnl, consecutive, daily_loss)
        else:
            consecutive = 0
            logger.info("Win recorded: pnl=%.4f | consecutive_losses reset to 0", pnl)

        # Check cooldown trigger
        cooldown_until = None
        trading_allowed = True
        cap_hit = state.get("risk", "daily_loss_cap_hit") or False

        if consecutive >= _MAX_CONSECUTIVE_LOSSES:
            cooldown_until = datetime.now(timezone.utc) + timedelta(minutes=_COOLDOWN_MINUTES)
            trading_allowed = False
            logger.warning(
                "Max consecutive losses (%d) hit. Cooldown until %s",
                _MAX_CONSECUTIVE_LOSSES,
                cooldown_until.isoformat(),
            )

        # Check daily cap
        day_start = self._day_start_balance or balance
        if day_start > 0 and (daily_loss / day_start) >= _DAILY_LOSS_CAP:
            cap_hit = True
            trading_allowed = False
            logger.warning(
                "Daily loss cap hit: %.2f%% of day-start balance. Suspending trading.",
                (daily_loss / day_start) * 100,
            )

        updates: dict = {
            "consecutive_losses": consecutive,
            "daily_loss": daily_loss,
            "daily_loss_cap_hit": cap_hit,
            "trading_allowed": trading_allowed,
        }
        if cooldown_until is not None:
            updates["cooldown_until"] = cooldown_until

        state.update_many("risk", updates)

    # ------------------------------------------------------------------
    # Cooldown expiry check
    # ------------------------------------------------------------------

    def check_cooldown_expiry(self) -> None:
        """
        Called at the start of each bot cycle.
        If cooldown_until has passed, reset consecutive_losses and restore trading_allowed.
        """
        cooldown_until = state.get("risk", "cooldown_until")
        if cooldown_until is None:
            return

        if isinstance(cooldown_until, str):
            try:
                cooldown_until = datetime.fromisoformat(cooldown_until)
            except ValueError:
                return

        if datetime.now(timezone.utc) >= cooldown_until:
            logger.info("Cooldown expired. Restoring trading.")
            state.update_many("risk", {
                "cooldown_until": None,
                "consecutive_losses": 0,
                "trading_allowed": True,
            })

    # ------------------------------------------------------------------
    # Day-start balance tracking
    # ------------------------------------------------------------------

    def set_day_start_balance(self, balance: float) -> None:
        """Call this at bot start or at UTC midnight reset."""
        self._day_start_balance = balance
        logger.debug("Day-start balance set: %.4f", balance)
