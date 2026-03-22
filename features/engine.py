"""
features/engine.py
FeatureEngine — computes all technical indicators used by AI model and strategy.
No lookahead bias. Returns a copy of the input DataFrame enriched with features.
"""
import pandas as pd
import numpy as np
import ta

from config.logging_config import get_logger

logger = get_logger(__name__)


class FeatureEngine:
    """
    Stateless feature computation engine.
    Safe to call multiple times on different DataFrames.
    """

    def compute(self, df: pd.DataFrame, add_target: bool = False) -> pd.DataFrame:
        """
        Takes raw OHLCV DataFrame, adds all indicator columns, drops NaN warmup rows.

        Args:
            df: DataFrame with columns [timestamp, open, high, low, close, volume]
            add_target: If True, adds binary target column (1 = next close > current close)
                        Only use for training, NEVER for live inference.

        Returns:
            Enriched DataFrame (copy — input is not mutated).
        """
        if df.empty:
            logger.warning("FeatureEngine.compute() called with empty DataFrame")
            return df.copy()

        out = df.copy()
        close = out["close"]
        high = out["high"]
        low = out["low"]
        volume = out["volume"]

        # ------------------------------------------------------------------
        # RSI — 14
        # ------------------------------------------------------------------
        rsi = ta.momentum.RSIIndicator(close=close, window=14)
        out["rsi_14"] = rsi.rsi()

        # ------------------------------------------------------------------
        # EMA — 10, 20, 50
        # ------------------------------------------------------------------
        out["ema_10"] = ta.trend.EMAIndicator(close=close, window=10).ema_indicator()
        out["ema_20"] = ta.trend.EMAIndicator(close=close, window=20).ema_indicator()
        out["ema_50"] = ta.trend.EMAIndicator(close=close, window=50).ema_indicator()

        # ------------------------------------------------------------------
        # MACD — 12/26/9
        # ------------------------------------------------------------------
        macd = ta.trend.MACD(close=close, window_fast=12, window_slow=26, window_sign=9)
        out["macd"] = macd.macd()
        out["macd_signal"] = macd.macd_signal()
        out["macd_diff"] = macd.macd_diff()

        # ------------------------------------------------------------------
        # Bollinger Bands — 20 / 2std
        # ------------------------------------------------------------------
        bb = ta.volatility.BollingerBands(close=close, window=20, window_dev=2)
        out["bb_upper"] = bb.bollinger_hband()
        out["bb_mid"] = bb.bollinger_mavg()
        out["bb_lower"] = bb.bollinger_lband()
        out["bb_width"] = bb.bollinger_wband()
        out["bb_percent"] = bb.bollinger_pband()

        # ------------------------------------------------------------------
        # Momentum — 10 period
        # ------------------------------------------------------------------
        out["momentum_10"] = close / close.shift(10) - 1

        # ------------------------------------------------------------------
        # Volume MA — 20 period
        # ------------------------------------------------------------------
        out["volume_ma_20"] = volume.rolling(window=20).mean()

        # ------------------------------------------------------------------
        # Target column (training only — no lookahead in live mode)
        # ------------------------------------------------------------------
        if add_target:
            out["target"] = (close.shift(-1) > close).astype(int)
            # Drop last row — target is NaN (no "next candle" yet)
            out = out.iloc[:-1]

        # ------------------------------------------------------------------
        # Drop warmup NaN rows (EMA-50 needs 50 bars, etc.)
        # ------------------------------------------------------------------
        feature_cols = [
            "rsi_14", "ema_10", "ema_20", "ema_50",
            "macd", "macd_signal", "macd_diff",
            "bb_upper", "bb_mid", "bb_lower", "bb_width", "bb_percent",
            "momentum_10", "volume_ma_20",
        ]
        out.dropna(subset=feature_cols, inplace=True)
        out.reset_index(drop=True, inplace=True)

        # Ensure all feature columns are float64
        for col in feature_cols:
            out[col] = out[col].astype("float64")

        logger.debug(
            "FeatureEngine: %d input rows → %d output rows (add_target=%s)",
            len(df), len(out), add_target,
        )
        return out

    # ------------------------------------------------------------------
    # Feature column names (useful for model training)
    # ------------------------------------------------------------------

    @staticmethod
    def feature_columns() -> list[str]:
        """Return the ordered list of feature column names used for ML training."""
        return [
            "rsi_14",
            "ema_10", "ema_20", "ema_50",
            "macd", "macd_signal", "macd_diff",
            "bb_upper", "bb_mid", "bb_lower", "bb_width", "bb_percent",
            "momentum_10",
            "volume_ma_20",
        ]
