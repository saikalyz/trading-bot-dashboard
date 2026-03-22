"""
monitoring/report.py
ReportGenerator — daily and session performance summaries.
Reads from SharedState and SQLite.
"""
from datetime import datetime, timezone, timedelta
from typing import Optional

from config.logging_config import get_logger
from config.settings import settings
from core.state import state
from data.storage import DataStorage

logger = get_logger(__name__)


class ReportGenerator:
    """Generates performance reports from SharedState and SQLite trade history."""

    def __init__(self) -> None:
        self._storage = DataStorage(settings.db_path)

    # ------------------------------------------------------------------
    # Daily summary
    # ------------------------------------------------------------------

    def daily_summary(self, date: Optional[datetime] = None) -> dict:
        """
        Performance summary for a given UTC date (defaults to today).
        Reads closed trades from SQLite for that date.
        """
        if date is None:
            date = datetime.now(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            )

        date_str = date.strftime("%Y-%m-%d")
        next_day = date + timedelta(days=1)

        # Filter trade history for this date
        all_trades = state.trade_history
        day_trades = [
            t for t in all_trades
            if t.get("status") == "CLOSED"
            and t.get("closed_at") is not None
            and date_str in str(t.get("closed_at", ""))
        ]

        total = len(day_trades)
        wins = [t for t in day_trades if (t.get("pnl") or 0) > 0]
        losses = [t for t in day_trades if (t.get("pnl") or 0) <= 0]
        gross_pnl = sum(t.get("pnl") or 0 for t in day_trades)

        # Determine mode breakdown
        modes: dict = {}
        for t in day_trades:
            m = t.get("mode", "UNKNOWN")
            modes[m] = modes.get(m, 0) + 1

        # Consecutive losses counter
        max_consec = 0
        current_consec = 0
        for t in day_trades:
            if (t.get("pnl") or 0) <= 0:
                current_consec += 1
                max_consec = max(max_consec, current_consec)
            else:
                current_consec = 0

        balance = state.balance or 0.0
        starting_balance = balance - gross_pnl if balance else 0.0

        return {
            "date": date_str,
            "total_trades": total,
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "win_rate": round(len(wins) / total, 4) if total > 0 else 0.0,
            "gross_pnl": round(gross_pnl, 4),
            "starting_balance": round(starting_balance, 4),
            "ending_balance": round(balance, 4),
            "pnl_pct": round(gross_pnl / starting_balance * 100, 2) if starting_balance else 0.0,
            "max_consecutive_losses": max_consec,
            "daily_loss_cap_hit": state.daily_loss_cap_hit,
            "error_count": state.error_count_session,
            "modes_used": modes,
        }

    # ------------------------------------------------------------------
    # Session summary (live, from SharedState)
    # ------------------------------------------------------------------

    def session_summary(self) -> dict:
        """
        Current session stats directly from SharedState.
        Used by the dashboard performance card.
        """
        return {
            "total_trades": state.total_trades,
            "winning_trades": state.winning_trades,
            "losing_trades": state.losing_trades,
            "total_pnl": state.total_pnl,
            "win_rate": state.win_rate,
            "max_drawdown": state.max_drawdown,
            "peak_balance": state.peak_balance,
            "balance": state.balance,
            "bot_status": state.bot_status,
            "trading_mode": state.trading_mode,
        }

    # ------------------------------------------------------------------
    # Log daily summary
    # ------------------------------------------------------------------

    def log_daily_summary(self) -> None:
        """
        Called by BotController at UTC midnight before reset_daily().
        Logs the daily summary at INFO level.
        """
        summary = self.daily_summary()
        logger.info("=" * 50)
        logger.info("DAILY SUMMARY — %s", summary["date"])
        logger.info("  Trades:    %d (W: %d | L: %d)", summary["total_trades"],
                    summary["winning_trades"], summary["losing_trades"])
        logger.info("  Win Rate:  %.1f%%", summary["win_rate"] * 100)
        logger.info("  Gross P&L: %.4f USDT (%.2f%%)", summary["gross_pnl"], summary["pnl_pct"])
        logger.info("  Daily Cap Hit: %s", summary["daily_loss_cap_hit"])
        logger.info("  Errors:    %d", summary["error_count"])
        logger.info("=" * 50)
