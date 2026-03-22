"""
strategy/hybrid_strategy.py
Hybrid trading strategy combining rule-based technical filters with an AI probability gate.
ALL conditions in the buy or sell set must be true to produce a signal.
Uses only the most recent row of the DataFrame (df.iloc[-1]).
"""
import pandas as pd

from config.logging_config import get_logger
from strategy.base import StrategyInterface

logger = get_logger(__name__)


class HybridStrategy(StrategyInterface):
    """
    Hybrid strategy:
    - Rule-based filters: EMA trend, RSI, short-term momentum confirmation
    - AI gate: probability threshold from trained ML model

    All buy conditions must be met → BUY
    All sell conditions must be met → SELL
    Otherwise → NONE
    """

    def __init__(
        self,
        ai_buy_threshold: float = 0.60,
        ai_sell_threshold: float = 0.40,
        rsi_overbought: float = 70.0,
        rsi_oversold: float = 30.0,
    ) -> None:
        self.ai_buy_threshold = ai_buy_threshold
        self.ai_sell_threshold = ai_sell_threshold
        self.rsi_overbought = rsi_overbought
        self.rsi_oversold = rsi_oversold

    def generate_signal(self, df: pd.DataFrame, ai_probability: float) -> str:
        """
        Returns "BUY", "SELL", or "NONE".

        Buy conditions (ALL must be true):
          1. Price > EMA_50 (uptrend)
          2. RSI_14 < rsi_overbought (not overbought)
          3. EMA_10 > EMA_20 (short-term momentum up)
          4. ai_probability >= ai_buy_threshold

        Sell conditions (ALL must be true):
          1. Price < EMA_50 (downtrend)
          2. RSI_14 > rsi_oversold (not oversold)
          3. EMA_10 < EMA_20 (short-term momentum down)
          4. ai_probability <= ai_sell_threshold
        """
        if df.empty:
            return "NONE"

        row = df.iloc[-1]

        try:
            price = float(row["close"])
            ema_10 = float(row["ema_10"])
            ema_20 = float(row["ema_20"])
            ema_50 = float(row["ema_50"])
            rsi = float(row["rsi_14"])
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Strategy: missing feature columns — %s", exc)
            return "NONE"

        # ------------------------------------------------------------------
        # BUY signal
        # ------------------------------------------------------------------
        buy = (
            price > ema_50                          # uptrend
            and rsi < self.rsi_overbought           # not overbought
            and ema_10 > ema_20                     # short-term momentum up
            and ai_probability >= self.ai_buy_threshold  # AI confirms
        )

        # ------------------------------------------------------------------
        # SELL signal
        # ------------------------------------------------------------------
        sell = (
            price < ema_50                          # downtrend
            and rsi > self.rsi_oversold             # not oversold
            and ema_10 < ema_20                     # short-term momentum down
            and ai_probability <= self.ai_sell_threshold  # AI confirms
        )

        if buy:
            logger.debug(
                "BUY signal: price=%.4f ema50=%.4f rsi=%.2f ema10=%.4f ema20=%.4f ai_p=%.4f",
                price, ema_50, rsi, ema_10, ema_20, ai_probability,
            )
            return "BUY"

        if sell:
            logger.debug(
                "SELL signal: price=%.4f ema50=%.4f rsi=%.2f ema10=%.4f ema20=%.4f ai_p=%.4f",
                price, ema_50, rsi, ema_10, ema_20, ai_probability,
            )
            return "SELL"

        return "NONE"
