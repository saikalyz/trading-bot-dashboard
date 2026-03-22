"""
backtesting/engine.py
Walk-forward backtesting simulation.
Called via: python main.py --backtest

Does NOT import from core/state.py.
Does NOT call any Binance API.
Pure offline simulation.
"""
import math
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from ai.model import AIModel
from config.logging_config import get_logger
from config.settings import settings
from data.storage import DataStorage
from features.engine import FeatureEngine
from strategy.hybrid_strategy import HybridStrategy

logger = get_logger(__name__)

_WARMUP_BARS = 60  # Skip first N candles for indicator warmup


def run_backtest(
    symbol: str = "BTCUSDT",
    interval: str = "1h",
    initial_balance: float = 1000.0,
    payout: float = 0.001,
) -> dict:
    """
    Simulate trading on historical data.
    payout: not used as fixed payout — represents min expected move (unused in Futures sim).
    Futures P&L = entry_price * quantity * price_change_pct

    Returns metrics dict and prints a formatted report.
    """
    logger.info("=== Backtest: %s %s | initial_balance=%.2f ===", symbol, interval, initial_balance)

    # ------------------------------------------------------------------
    # 1. Load data
    # ------------------------------------------------------------------
    storage = DataStorage(settings.db_path)
    df_raw = storage.load_candles(symbol, interval, limit=10_000)

    if df_raw.empty:
        logger.error("No data for %s %s. Run --collect first.", symbol, interval)
        return {}

    # ------------------------------------------------------------------
    # 2. Feature engineering
    # ------------------------------------------------------------------
    engine = FeatureEngine()
    df = engine.compute(df_raw, add_target=False)

    if len(df) < _WARMUP_BARS + 2:
        logger.error("Not enough data after feature warmup. Need at least %d rows.", _WARMUP_BARS + 2)
        return {}

    # ------------------------------------------------------------------
    # 3. Load AI model
    # ------------------------------------------------------------------
    ai_model = AIModel(settings.model_path)
    ai_model.load()
    if not ai_model.is_loaded():
        logger.warning("No trained model found. AI probability will be 0.5 (neutral).")

    strategy = HybridStrategy()

    # ------------------------------------------------------------------
    # 4. Walk-forward simulation
    # ------------------------------------------------------------------
    balance = initial_balance
    peak_balance = initial_balance
    max_drawdown = 0.0

    trades: list[dict] = []
    balance_curve: list[float] = [balance]

    # Simple risk: 1% per trade
    risk_per_trade = 0.01
    consecutive_losses = 0
    max_consec_losses = 3
    in_cooldown = False
    cooldown_remaining = 0

    for i in range(_WARMUP_BARS, len(df) - 1):
        current_window = df.iloc[: i + 1]
        current_row = df.iloc[i]
        next_row = df.iloc[i + 1]

        # Cooldown logic
        if in_cooldown:
            cooldown_remaining -= 1
            if cooldown_remaining <= 0:
                in_cooldown = False
                consecutive_losses = 0
            continue

        if balance <= 0:
            break

        # AI probability
        ai_proba = ai_model.predict_proba(current_window)

        # Generate signal
        signal = strategy.generate_signal(current_window, ai_proba)

        if signal == "NONE":
            balance_curve.append(balance)
            continue

        # Position size
        entry_price = float(current_row["close"])
        qty = (balance * risk_per_trade) / entry_price
        qty = round(max(qty, 0.001), 3)

        # Exit price = next candle close
        exit_price = float(next_row["close"])

        # P&L calculation (Futures)
        if signal == "BUY":
            pnl = (exit_price - entry_price) * qty
        else:  # SELL / SHORT
            pnl = (entry_price - exit_price) * qty

        balance += pnl

        # Drawdown tracking
        if balance > peak_balance:
            peak_balance = balance
        drawdown = (peak_balance - balance) / peak_balance
        if drawdown > max_drawdown:
            max_drawdown = drawdown

        # Consecutive losses
        if pnl < 0:
            consecutive_losses += 1
        else:
            consecutive_losses = 0

        if consecutive_losses >= max_consec_losses:
            in_cooldown = True
            cooldown_remaining = 5  # skip 5 candles as cooldown

        trades.append({
            "index": i,
            "timestamp": str(current_row.get("timestamp", "")),
            "signal": signal,
            "entry_price": entry_price,
            "exit_price": exit_price,
            "quantity": qty,
            "pnl": round(pnl, 6),
            "balance_after": round(balance, 4),
        })
        balance_curve.append(balance)

    # ------------------------------------------------------------------
    # 5. Metrics
    # ------------------------------------------------------------------
    if not trades:
        logger.warning("No trades executed in backtest.")
        return {"total_trades": 0}

    pnls = [t["pnl"] for t in trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]

    total_pnl = sum(pnls)
    total_pnl_pct = total_pnl / initial_balance

    # Sharpe ratio (annualized using per-trade returns)
    returns = np.array(pnls) / initial_balance
    sharpe = 0.0
    if len(returns) > 1 and returns.std() > 0:
        candle_periods_per_year = _candle_periods_per_year(interval)
        sharpe = float((returns.mean() / returns.std()) * math.sqrt(candle_periods_per_year))

    metrics = {
        "symbol": symbol,
        "interval": interval,
        "initial_balance": initial_balance,
        "final_balance": round(balance, 4),
        "total_trades": len(trades),
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(len(wins) / len(trades), 4),
        "total_pnl": round(total_pnl, 4),
        "total_pnl_pct": round(total_pnl_pct * 100, 2),
        "max_drawdown": round(max_drawdown * 100, 2),
        "max_drawdown_pct": round(max_drawdown * 100, 2),
        "sharpe_ratio": round(sharpe, 4),
        "avg_trade_pnl": round(sum(pnls) / len(pnls), 6),
        "best_trade": round(max(pnls), 6),
        "worst_trade": round(min(pnls), 6),
    }

    # ------------------------------------------------------------------
    # 6. Print formatted report
    # ------------------------------------------------------------------
    _print_report(metrics)
    return metrics


def _print_report(m: dict) -> None:
    print("\n" + "=" * 55)
    print(f"  BACKTEST REPORT — {m['symbol']} {m['interval']}")
    print("=" * 55)
    print(f"  Initial Balance  : ${m['initial_balance']:>12,.2f}")
    print(f"  Final Balance    : ${m['final_balance']:>12,.2f}")
    print(f"  Total P&L        : ${m['total_pnl']:>+12,.4f}  ({m['total_pnl_pct']:+.2f}%)")
    print(f"  Total Trades     : {m['total_trades']:>12}")
    print(f"  Win Rate         : {m['win_rate'] * 100:>11.1f}%")
    print(f"  Winning Trades   : {m['winning_trades']:>12}")
    print(f"  Losing Trades    : {m['losing_trades']:>12}")
    print(f"  Best Trade       : ${m['best_trade']:>+12,.6f}")
    print(f"  Worst Trade      : ${m['worst_trade']:>+12,.6f}")
    print(f"  Avg Trade P&L    : ${m['avg_trade_pnl']:>+12,.6f}")
    print(f"  Max Drawdown     : {m['max_drawdown']:>11.2f}%")
    print(f"  Sharpe Ratio     : {m['sharpe_ratio']:>12.4f}")
    print("=" * 55 + "\n")


def _candle_periods_per_year(interval: str) -> int:
    mapping = {
        "1m": 525_600, "5m": 105_120, "15m": 35_040, "30m": 17_520,
        "1h": 8_760, "2h": 4_380, "4h": 2_190, "6h": 1_460,
        "8h": 1_095, "12h": 730, "1d": 365,
    }
    return mapping.get(interval, 8_760)
